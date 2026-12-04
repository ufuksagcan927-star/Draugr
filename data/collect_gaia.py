"""Draugr'un dil modeli için girdi verisi: Gaia DR3'ten katmanlı yıldız örneği.

Draugr'un dil modeli sürümü, yıldız kartındaki ölçülmüş değerlerden serbest anlatım yazacak.
Bunun için önce çok çeşitli yıldızların gerçek ölçümleri gerekiyor: sıcak ve soğuk, dev ve cüce,
metalce fakir ve zengin, çift, değişken, yakın ve uzak. Bu betik onları Gaia DR3'ten (ESA arşivi,
ADQL / TAP) katman katman çeker ve sitedeki yıldız kartının alan adlarına çevirir
(LichSpec web/js/app.js gaiaToStar ile aynı eşleme). Hiçbir değer uydurulmaz: boş alan boş kalır.

Bağımlılık: yalnızca Python 3.9+ standart kütüphanesi. Kaggle'da da aynen çalışır.

  python data/collect_gaia.py --out out/                 # tam örnek (~40 bin yıldız)
  python data/collect_gaia.py --out out/ --scale 0.05    # hızlı deneme
"""
import argparse
import csv
import io
import json
import random
from concurrent.futures import ThreadPoolExecutor
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

TAP = "https://gea.esac.esa.int/tap-server/tap/sync"

COLS = """g.source_id, g.ra, g.dec, g.l, g.b, g.phot_g_mean_mag, g.bp_rp, g.parallax, g.parallax_error,
  g.pmra, g.pmdec, g.radial_velocity, g.radial_velocity_error, g.ruwe, g.non_single_star,
  g.phot_variable_flag, g.has_xp_continuous, g.has_rvs,
  ap.teff_gspphot, ap.logg_gspphot, ap.mh_gspphot, ap.radius_gspphot, ap.distance_gspphot, ap.ag_gspphot,
  ap.teff_gspspec, ap.logg_gspspec, ap.mh_gspspec, ap.fem_gspspec, ap.alphafe_gspspec, ap.cafe_gspspec,
  ap.mgfe_gspspec, ap.sife_gspspec, ap.tife_gspspec, ap.flags_gspspec,
  ap.lum_flame, ap.mass_flame, ap.age_flame, ap.radius_flame, ap.evolstage_flame,
  ap.spectraltype_esphs, ap.classprob_dsc_combmod_star"""

FROM = """FROM gaiadr3.gaia_source AS g
JOIN gaiadr3.astrophysical_parameters AS ap ON ap.source_id = g.source_id"""

# (ad, istenen satır, koşul). Her katman gökyüzünün rastgele seçilmiş HEALPix piksellerinden toplanır.
STRATA = [
    ("genel",       9000, "g.phot_g_mean_mag < 17 AND ap.teff_gspphot IS NOT NULL"),
    ("rvs_element", 5000, "ap.fem_gspspec IS NOT NULL AND ap.mh_gspspec IS NOT NULL"),
    ("flame_yas",   4000, "ap.age_flame IS NOT NULL AND ap.mass_flame IS NOT NULL"),
    ("sicak",       2500, "ap.teff_gspphot > 10000 AND g.phot_g_mean_mag < 17"),
    ("kirmizi_cuce",2500, "ap.teff_gspphot < 3700 AND ap.logg_gspphot > 4.5 AND g.parallax_over_error > 5"),
    ("dev",         2500, "ap.logg_gspphot < 2.5 AND g.phot_g_mean_mag < 16"),
    ("beyaz_cuce",  2000, "g.parallax_over_error > 10 AND g.bp_rp < 0.8 "
                          "AND g.phot_g_mean_mag + 5 * LOG10(g.parallax / 100) > 10"),
    ("metal_fakir", 2000, "(ap.mh_gspspec < -1.5 OR ap.mh_gspphot < -1.5) AND g.phot_g_mean_mag < 16"),
    ("cift",        2000, "(g.ruwe > 1.4 OR g.non_single_star > 0) AND g.phot_g_mean_mag < 16"),
    ("degisken",    2500, "g.phot_variable_flag = 'VARIABLE' AND g.phot_g_mean_mag < 17"),
    ("yakin",       2000, "g.parallax > 40"),
    ("hizli",       1000, "ABS(g.radial_velocity) > 150"),
]
# Gökyüzü başına çok seyrek katmanlar: piksel piksel aramak yerine tüm gökten tek sorgu
# (Gaia'nın random_index sırasıyla, yani rastgele). Bu iki koşul arşivde dizinli, sorgu saniyeler sürer.
WHOLE_SKY = {"yakin", "hizli"}


def tap(query, retries=5):
    """Kısa eşzamanlı TAP sorgusu. Anonim kullanıcıya iş başına 60 s tanınıyor; bu yüzden her sorgu
    gökyüzünün küçük bir parçasına (source_id aralığı = HEALPix pikseli) bakar ve birkaç saniye sürer."""
    data = urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": query}).encode()
    for k in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(TAP, data=data), timeout=90) as r:
                text = r.read().decode("utf-8")
            if text.lstrip().startswith("<"):
                raise RuntimeError(text[:400])
            return list(csv.DictReader(io.StringIO(text)))
        except Exception as e:  # ağ hatası ya da sunucu meşgul: bekleyip yeniden dene
            if k == retries - 1:
                raise
            print(f"  yeniden deneniyor ({e.__class__.__name__}: {str(e)[:120]})", file=sys.stderr)
            time.sleep(5 * 2 ** k)


def num(x):
    if x is None or x == "":
        return None
    try:
        f = float(x)
    except ValueError:
        return x
    return int(f) if f.is_integer() and abs(f) < 2**53 and "." not in x and "e" not in x.lower() else f


# Gaia sütunu → yıldız kartı alanı (LichSpec web/js/app.js gaiaToStar)
CARD = {
    "bp_rp": "bprp", "teff_gspphot": "teff", "logg_gspphot": "logg", "mh_gspphot": "mh", "radius_gspphot": "rad",
    "teff_gspspec": "teff_s", "logg_gspspec": "logg_s", "mh_gspspec": "mh_s", "fem_gspspec": "fem",
    "alphafe_gspspec": "alpha", "cafe_gspspec": "ca", "mgfe_gspspec": "mg", "sife_gspspec": "si",
    "tife_gspspec": "ti", "radial_velocity": "rv", "pmra": "pmra", "pmdec": "pmdec", "ruwe": "ruwe",
    "lum_flame": "lumf", "mass_flame": "mass", "age_flame": "age", "phot_g_mean_mag": "g",
}


def to_card(row):
    s = {"ra": row["ra"], "dec": row["dec"], "gaia": str(row["source_id"]), "_origin": "gaia"}
    for k, v in CARD.items():
        if row.get(k) is not None:
            s[v] = row[k]
    if row.get("parallax") is not None and row.get("parallax_error"):
        s["plx"], s["eplx"] = row["parallax"], row["parallax_error"]
    if row.get("spectraltype_esphs"):
        s["sp"] = str(row["spectraltype_esphs"]).strip()
    if row.get("phot_variable_flag") == "VARIABLE":
        s["var"] = "1"
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="out")
    ap.add_argument("--scale", type=float, default=1.0, help="katman boyutlarını bu oranla çarp")
    ap.add_argument("--threads", type=int, default=4, help="aynı anda kaç sorgu")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seen, rows = set(), []
    cache = out / "strata"
    cache.mkdir(exist_ok=True)
    for i, (name, n, where) in enumerate(STRATA):
        n = max(1, int(n * a.scale))
        cf = cache / f"{name}_{n}.json"
        if cf.exists():  # yarıda kalan bir çalışmayı sürdür: biten katman yeniden sorgulanmaz
            got = json.loads(cf.read_text(encoding="utf-8"))
            print(f"{name:13s} {len(got):6d} yıldız (önceki çalışmadan)", file=sys.stderr)
        elif name in WHOLE_SKY:
            t0 = time.time()
            q = f"SELECT TOP {n} {COLS}\n{FROM}\nWHERE {where}"
            try:
                got = tap(q + "\nORDER BY g.random_index", retries=2)
            except Exception:  # sıralama 60 s'yi aşarsa sırasız (arşivin kendi sırası)
                got = tap(q)
            print(f"{name:13s} {len(got):6d} yıldız, tüm gök ({time.time() - t0:.0f} s)", file=sys.stderr)
        else:
            # Gaia source_id'si yıldızın HEALPix (seviye 12, iç içe) pikselini taşır: source_id // 2**35.
            # Seviye 5 pikseli p, source_id aralığı [p * 2**49, (p + 1) * 2**49) demek. Pikseller karıştırılıp
            # her birinden en çok k yıldız alınır; böylece örnek tüm gökyüzüne yayılır.
            pix = list(range(12 * 4 ** 5))
            random.Random(1000 + i).shuffle(pix)
            k = max(5, -(-n // 120))
            got, used, t0 = [], 0, time.time()

            def one(p):
                q = (f"SELECT TOP {k} {COLS}\n{FROM}\nWHERE g.source_id BETWEEN {p << 49} AND {((p + 1) << 49) - 1}\n"
                     f"AND {where}")
                return tap(q)

            with ThreadPoolExecutor(a.threads) as ex:
                while len(got) < n and used < len(pix):
                    batch = pix[used:used + a.threads * 4]
                    used += len(batch)
                    for res in ex.map(one, batch):
                        got.extend(res)
            got = got[:n]
            print(f"{name:13s} {len(got):6d} yıldız, {used} piksel ({time.time() - t0:.0f} s)", file=sys.stderr)
        cf.write_text(json.dumps(got), encoding="utf-8")
        for r in got:
            r = {kk: (v if kk == "source_id" else num(v)) for kk, v in r.items()}
            sid = str(r["source_id"])
            if sid in seen:
                continue
            seen.add(sid)
            r["source_id"] = sid
            r["stratum"] = name
            rows.append(r)
    # Değişkenlerin türü (Gaia DR3 vari_classifier_result): ayrı, küçük sorgularla
    var_ids = [r["source_id"] for r in rows if r.get("phot_variable_flag") == "VARIABLE"]
    vclass = {}
    for j in range(0, len(var_ids), 500):
        part = ",".join(var_ids[j:j + 500])
        for v in tap(f"SELECT source_id, best_class_name FROM gaiadr3.vari_classifier_result WHERE source_id IN ({part})"):
            vclass[v["source_id"]] = v["best_class_name"]
    for r in rows:
        r["vari_class"] = vclass.get(r["source_id"])
    print(f"değişken türü bulunan: {len(vclass)} / {len(var_ids)}", file=sys.stderr)
    with open(out / "gaia_raw.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "cards.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"id": "gaia:" + r["source_id"], "stratum": r["stratum"], "card": to_card(r),
                                "extra": {k: r.get(k) for k in ("distance_gspphot", "ag_gspphot", "evolstage_flame",
                                          "radius_flame", "non_single_star", "vari_class", "has_xp_continuous",
                                          "has_rvs", "flags_gspspec", "classprob_dsc_combmod_star", "l", "b")}},
                               ensure_ascii=False) + "\n")
    print(f"toplam {len(rows)} yıldız → {out}/gaia_raw.jsonl, {out}/cards.jsonl", file=sys.stderr)


if __name__ == "__main__":
    main()
