"""LichSpec modellerinin (Poltergeist, Phobetor) tahminlerini taşıyan kart alanları ve şablon cümleleri.

Draugr yalnızca kartı okur. Poltergeist ve Phobetor'un tahminleri karta kaynaklı ve hata paylı alanlar olarak
yazılır; Draugr bunları "ölçülmüş değil, modelin tahmini" diye anlatmayı bu şablonlardan öğrenir.

Kart biçimi (site de aynı alanları yazmalı):

  Yıldız kartına Poltergeist (Gaia XP tayfından):
    "pg": {"teff": 5790, "teff_e": 70, "logg": 4.41, "logg_e": 0.1, "feh": -0.12, "feh_e": 0.07,
           "mg_fe": 0.05, "mg_fe_e": 0.06, ...}             # yalnızca güvenilir/kullanılabilir elementler

  Phobetor'un görüntüde bulduğu cisim için ayrı kart:
    {"kaynak": "phobetor", "mod": "euclid" | "genis", "sinif": "galaksi" | "yildiz" | "kuasar" | "acik_kume" |
     "kuresel_kume" | "gezegenimsi_bulutsu" | "bulutsu", "olasilik": 0.93, "mag": 21.3,
     "z": 0.45, "isik_yolu_gyr": 4.6, "kutle_milyar": 2.0, "sfr": 1.8, "yaricap_yaysn": 0.8,
     "sersic": 1.2, "eksen_orani": 0.6, "gz": {"sarmal": 0.62, "puruzsuz": 0.25, "birlesme": 0.05, "yandan": 0.1},
     "boyut_yaydk": 12.5}

EĞİTİM VERİSİ İÇİN NOT: Kart yıldızlarının Gaia XP tayfları bu ortamdan indirilemediği için eğitimdeki pg ve
Phobetor değerleri gerçekçi dağılımlardan üretilir (Poltergeist: kartın Gaia değerine modelin test saçılması kadar
gürültü; Phobetor: Euclid/OpenNGC aralıkları). Draugr sayıları kendisi bilmez, karttan okur; burada öğrendiği
yalnızca bu alanları doğru kaynakla anlatmaktır. Gerçek kullanımda değerleri site, modellerin kendi çıktısından yazar.
"""
import math

# Poltergeist test saçılması (results/test_sonuclari.csv) ve kullanılabilir elementler (±0,2 içinde ≥ %82)
PG_ELEMENT = {"ni": 0.028, "cr": 0.029, "ti": 0.041, "si": 0.043, "mn": 0.046, "ca": 0.052, "v": 0.053,
              "co": 0.053, "sc": 0.054, "mg": 0.056, "na": 0.057, "c": 0.059, "cu": 0.065, "k": 0.085,
              "y": 0.086, "n": 0.089, "zn": 0.097, "al": 0.099, "ba": 0.103, "o": 0.131}
SEMBOL = {k: (k[0].upper() + k[1:]) for k in PG_ELEMENT}


def sayi(x, nd, dil):
    """Sayıyı dile göre yazar: TR 1.234,5 / EN 1,234.5."""
    s = f"{x:,.{nd}f}"
    if dil == "tr":
        s = s.replace(",", "_").replace(".", ",").replace("_", ".")
    return s


def yuzde(x, dil):
    v = round(100 * x)
    return f"%{v}" if dil == "tr" else f"{v}%"


def isik_yolu_gyr(z, h0=67.7, om=0.31):
    """Düz ΛCDM'de geri bakış zamanı (milyar yıl)."""
    if z <= 0:
        return 0.0
    n = 400
    h = z / n
    f = [1 / ((1 + x) * math.sqrt(om * (1 + x) ** 3 + 1 - om)) for x in (i * h for i in range(n + 1))]
    integral = h / 3 * (f[0] + f[-1] + 4 * sum(f[1:-1:2]) + 2 * sum(f[2:-1:2]))
    return 977.8 / h0 * integral


# ---------------------------------------------------------------- Poltergeist (yıldız kartı)

def pg_uret(facts, rng):
    """Eğitim için gerçekçi bir Poltergeist çıktısı (kartın Gaia değerine modelin saçılması kadar gürültü)."""
    d = facts.get("derived", {})
    teff = facts.get("teff_s") or facts.get("teff") or d.get("teff")
    if not teff or not (3000 < teff < 8000):
        return None
    pg = {}
    e = rng.uniform(45, 140) * (1.6 if teff > 6500 else 1.0)
    pg["teff"] = round(teff + rng.gauss(0, 65))
    pg["teff_e"] = round(e)
    logg = facts.get("logg_s") or facts.get("logg")
    if logg is None:
        logg = rng.choice([4.4, 4.5, 4.3, 3.9, 2.5, 2.8])
    pg["logg"] = round(logg + rng.gauss(0, 0.1), 2)
    pg["logg_e"] = round(rng.uniform(0.06, 0.2), 2)
    mh = facts.get("mh_s", facts.get("mh"))
    if mh is None:
        mh = rng.gauss(-0.15, 0.3)
    pg["feh"] = round(mh + rng.gauss(0, 0.066), 2)
    pg["feh_e"] = round(rng.uniform(0.04, 0.15), 2)
    alfa = max(0.0, -0.3 * pg["feh"]) if pg["feh"] < 0 else 0.0
    # Site (LichSpec PR 18) 20 elementin hepsini yazar; eğitimde hem tam liste hem kısa listeler görülsün
    n_el = len(PG_ELEMENT) if rng.random() < 0.5 else rng.randint(2, 8)
    for el in sorted(rng.sample(sorted(PG_ELEMENT), n_el), key=list(PG_ELEMENT).index):
        s = PG_ELEMENT[el]
        taban = alfa if el in ("mg", "si", "ca", "ti", "o") else 0.0
        pg[f"{el}_fe"] = round(taban + rng.gauss(0, 0.08), 2)
        pg[f"{el}_fe_e"] = round(s * rng.uniform(0.7, 1.6), 2)
    return pg


def _metal(feh, dil):
    if feh > 0.15:
        return "Güneş'ten daha metal zengin" if dil == "tr" else "richer in metals than the Sun"
    if feh >= -0.15:
        return "Güneş'e benzer metal bolluğunda" if dil == "tr" else "about as rich in metals as the Sun"
    if feh >= -0.5:
        return "Güneş'ten biraz metal fakir" if dil == "tr" else "slightly poorer in metals than the Sun"
    return ("Güneş'e göre belirgin biçimde metal fakir" if dil == "tr"
            else "clearly poorer in metals than the Sun")


def pg_cumleler(pg):
    """[(konular, tr, en)] — Poltergeist cümleleri."""
    out = []
    if "teff" in pg:
        t = [sayi(pg["teff"], 0, d) for d in ("tr", "en")]
        e = [sayi(pg["teff_e"], 0, d) for d in ("tr", "en")]
        out.append(({"sicaklik", "poltergeist"},
                    f"Poltergeist, Gaia XP tayfından yüzey sıcaklığını {t[0]} ± {e[0]} K olarak tahmin ediyor.",
                    f"From the Gaia XP spectrum, Poltergeist estimates its surface temperature at {t[1]} ± {e[1]} K."))
    if "logg" in pg:
        g = [sayi(pg["logg"], 2, d) for d in ("tr", "en")]
        e = [sayi(pg["logg_e"], 2, d) for d in ("tr", "en")]
        out.append(({"cekim", "poltergeist"},
                    f"Poltergeist'e göre yüzey çekimi log g = {g[0]} ± {e[0]}.",
                    f"Poltergeist gives its surface gravity as log g = {g[1]} ± {e[1]}."))
    if "feh" in pg:
        f = [sayi(pg["feh"], 2, d) for d in ("tr", "en")]
        e = [sayi(pg["feh_e"], 2, d) for d in ("tr", "en")]
        out.append(({"kimya", "poltergeist"},
                    f"Poltergeist'in tahminiyle metal bolluğu [Fe/H] = {f[0]} ± {e[0]} → {_metal(pg['feh'], 'tr')}.",
                    f"Poltergeist puts its metallicity at [Fe/H] = {f[1]} ± {e[1]} → {_metal(pg['feh'], 'en')}."))
    els = [k[:-3] for k in pg if k.endswith("_fe") and not k.endswith("_e") and k != "feh"]
    if els:
        tr = ", ".join(f"[{SEMBOL[x]}/Fe] = {sayi(pg[x + '_fe'], 2, 'tr')} ± {sayi(pg[x + '_fe_e'], 2, 'tr')}" for x in els)
        en = ", ".join(f"[{SEMBOL[x]}/Fe] = {sayi(pg[x + '_fe'], 2, 'en')} ± {sayi(pg[x + '_fe_e'], 2, 'en')}" for x in els)
        out.append(({"kimya", "poltergeist"},
                    f"Poltergeist'in tahmin ettiği element oranları: {tr}.",
                    f"Element ratios estimated by Poltergeist: {en}."))
    return out


# ---------------------------------------------------------------- Phobetor (görüntüdeki cisim kartı)

SINIF_TR = {"galaksi": "bir galaksi", "yildiz": "bir yıldız", "kuasar": "bir kuasar",
            "acik_kume": "bir açık yıldız kümesi", "kuresel_kume": "bir küresel yıldız kümesi",
            "gezegenimsi_bulutsu": "bir gezegenimsi bulutsu", "bulutsu": "bir bulutsu"}
SINIF_EN = {"galaksi": "a galaxy", "yildiz": "a star", "kuasar": "a quasar", "acik_kume": "an open star cluster",
            "kuresel_kume": "a globular star cluster", "gezegenimsi_bulutsu": "a planetary nebula",
            "bulutsu": "a nebula"}
MOD_TR = {"euclid": "Euclid görüntüsünde", "genis": "DSS2 fotoğraf plakasında"}
MOD_EN = {"euclid": "in the Euclid image", "genis": "on the DSS2 photographic plate"}


def phobetor_uret(rng):
    mod = "euclid" if rng.random() < 0.6 else "genis"
    if mod == "euclid":
        sinif = rng.choices(["galaksi", "yildiz", "kuasar"], [0.75, 0.17, 0.08])[0]
    else:
        sinif = rng.choices(["galaksi", "acik_kume", "kuresel_kume", "gezegenimsi_bulutsu", "bulutsu"],
                            [0.45, 0.2, 0.1, 0.12, 0.13])[0]
    f = {"kaynak": "phobetor", "mod": mod, "sinif": sinif, "olasilik": round(rng.uniform(0.35, 0.99), 2)}
    if rng.random() < 0.8:
        f["mag"] = round(rng.uniform(17, 25) if mod == "euclid" else rng.uniform(6, 15), 1)
    if mod == "euclid" and sinif == "galaksi":
        if rng.random() < 0.85:
            z = round(math.exp(rng.uniform(math.log(0.03), math.log(3.0))), 2)
            f["z"] = z
            f["isik_yolu_gyr"] = round(isik_yolu_gyr(z), 1)
        if rng.random() < 0.75:
            f["kutle_milyar"] = round(10 ** rng.uniform(-1.5, 2.3), 1 if rng.random() < 0.5 else 2)
            if f["kutle_milyar"] == 0:
                f["kutle_milyar"] = 0.05
        if rng.random() < 0.7:
            lm = math.log10(f.get("kutle_milyar", 10 ** rng.uniform(-1.5, 2.3)))
            sfr = 10 ** (0.7 * lm + rng.gauss(0, 0.5) - (rng.random() < 0.25) * rng.uniform(1, 2))  # kimi sönük
            f["sfr"] = round(sfr, 1 if sfr >= 10 else 2)
        if rng.random() < 0.8:
            f["yaricap_yaysn"] = round(10 ** rng.uniform(-1, 0.6), 2)
            f["sersic"] = round(10 ** rng.uniform(-0.3, 0.7), 1)
            f["eksen_orani"] = round(rng.uniform(0.1, 1.0), 2)
        if rng.random() < 0.6:
            a = [rng.random() for _ in range(3)]
            s = sum(a)
            f["gz"] = {"sarmal": round(a[0] / s, 2), "puruzsuz": round(a[1] / s, 2),
                       "birlesme": round(rng.uniform(0, 0.25), 2), "yandan": round(rng.uniform(0, 0.6), 2)}
    elif sinif == "kuasar":
        if rng.random() < 0.85:
            z = round(rng.uniform(0.5, 5.0), 2)
            f["z"] = z
            f["isik_yolu_gyr"] = round(isik_yolu_gyr(z), 1)
    elif mod == "genis":
        f["boyut_yaydk"] = round(10 ** rng.uniform(-0.5, 1.8), 1)
        f["eksen_orani"] = round(rng.uniform(0.2, 1.0), 2)
    return f


def phobetor_cumleler(f):
    """[(konular, tr, en)] — Phobetor kartının anlatımı."""
    out = []
    s, m = f["sinif"], f["mod"]
    out.append(({"sinif"},
                f"Phobetor {MOD_TR[m]} {SINIF_TR[s]} buldu (eminlik {yuzde(f['olasilik'], 'tr')}).",
                f"Phobetor found {SINIF_EN[s]} {MOD_EN[m]} (confidence {yuzde(f['olasilik'], 'en')})."))
    if "mag" in f:
        bant_tr, bant_en = ("Euclid VIS bandındaki", "in the Euclid VIS band") if m == "euclid" else (
            "fotoğraf plakasındaki", "on the photographic plate")
        out.append(({"parlaklik"},
                    f"{bant_tr[0].upper() + bant_tr[1:]} parlaklığı {sayi(f['mag'], 1, 'tr')} kadir.",
                    f"Its brightness {bant_en} is {sayi(f['mag'], 1, 'en')} mag."))
    if "z" in f:
        z = [sayi(f["z"], 2, d) for d in ("tr", "en")]
        t = [sayi(f["isik_yolu_gyr"], 1, d) for d in ("tr", "en")]
        out.append(({"uzaklik", "isik_yolu"},
                    f"Phobetor'un tahminine göre kırmızıya kayması z ≈ {z[0]}: ışığı bize doğru yaklaşık {t[0]} milyar yıl önce yola çıktı.",
                    f"Phobetor estimates its redshift at z ≈ {z[1]}: its light set out towards us about {t[1]} billion years ago."))
    if "kutle_milyar" in f:
        nd = 2 if f["kutle_milyar"] < 1 else 1
        k = [sayi(f["kutle_milyar"], nd, d) for d in ("tr", "en")]
        out.append(({"kutle"},
                    f"Tahmini yıldız kütlesi yaklaşık {k[0]} milyar Güneş kütlesi.",
                    f"Its estimated stellar mass is about {k[1]} billion solar masses."))
    if "sfr" in f:
        r = [sayi(f["sfr"], 1 if f["sfr"] >= 10 else 2, d) for d in ("tr", "en")]
        out.append(({"yildiz_olusumu"},
                    f"Tahmine göre yılda yaklaşık {r[0]} Güneş kütlesi kadar yeni yıldız oluşturuyor.",
                    f"By the estimate it forms about {r[1]} solar masses of new stars a year."))
    if "yaricap_yaysn" in f:
        r = [sayi(f["yaricap_yaysn"], 2, d) for d in ("tr", "en")]
        out.append(({"yaricap"},
                    f"Görünür yarıçapı yaklaşık {r[0]} yay saniyesi (tahmin).",
                    f"Its apparent radius is about {r[1]} arcseconds (estimate)."))
    if "sersic" in f:
        n = f["sersic"]
        tr_b = "diske benzer" if n < 2 else "eliptik galaksilere benzer" if n > 3.5 else "disk ile eliptik arası"
        en_b = "disc-like" if n < 2 else "like an elliptical galaxy" if n > 3.5 else "between a disc and an elliptical"
        out.append(({"bicim"},
                    f"Işık dağılımı {tr_b}: Sérsic indeksi {sayi(n, 1, 'tr')}, eksen oranı {sayi(f['eksen_orani'], 2, 'tr')}.",
                    f"Its light profile is {en_b}: Sérsic index {sayi(n, 1, 'en')}, axis ratio {sayi(f['eksen_orani'], 2, 'en')}."))
    if "gz" in f:
        g = f["gz"]
        out.append(({"bicim"},
                    f"Galaxy Zoo tarzı biçim oylarında sarmal {yuzde(g['sarmal'], 'tr')}, pürüzsüz {yuzde(g['puruzsuz'], 'tr')}, "
                    f"birleşme {yuzde(g['birlesme'], 'tr')}, yandan görünüm {yuzde(g['yandan'], 'tr')}.",
                    f"In Galaxy Zoo style shape votes: spiral {yuzde(g['sarmal'], 'en')}, smooth {yuzde(g['puruzsuz'], 'en')}, "
                    f"merger {yuzde(g['birlesme'], 'en')}, edge-on {yuzde(g['yandan'], 'en')}."))
    if "boyut_yaydk" in f:
        b = [sayi(f["boyut_yaydk"], 1, d) for d in ("tr", "en")]
        out.append(({"yaricap", "bicim"},
                    f"Görüntüdeki büyük ekseni yaklaşık {b[0]} yay dakikası, eksen oranı {sayi(f['eksen_orani'], 2, 'tr')} (tahmin).",
                    f"Its major axis in the image is about {b[1]} arcminutes, with an axis ratio of {sayi(f['eksen_orani'], 2, 'en')} (estimate)."))
    out.append(({"phobetor"},
                "Bu değerler ölçüm değil, Phobetor'un görüntüden yaptığı tahminler.",
                "These values are not measurements but Phobetor's estimates from the image."))
    return out
