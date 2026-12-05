"""Ön eğitim metnini toplar: Türkçe Vikipedi, FineWeb-2 Türkçe, İngilizce Vikipedi'nin astronomi maddeleri
ve (varsa) Antigravity'nin topladığı ek astronomi metinleri. Her kaynak ayrı bir .jsonl.gz olur.

Kaggle'da ya da Colab'da çalışır (Hugging Face'ten akışla indirir, diske hepsini indirmez).

    python lm/derlem.py --cikti /content/ham --web_kelime 600_000_000          # Colab, tam
    python lm/derlem.py --cikti /kaggle/working/ham --deneme                     # Kaggle, küçük deneme

Lisanslar: Vikipedi CC BY-SA 4.0 · FineWeb-2 ODC-By 1.0 (Common Crawl kullanım koşullarıyla).
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import time

VIKI_SURUM = "20231101"

# Astronomi süzgeci: başlık + metnin başında geçen farklı anahtar sözcük sayısı.
ASTRO_TR = [r"takımyıldız", r"gökada", r"galaksi", r"bulutsu", r"nebula", r"ötegezegen", r"gezegen", r"süpernova",
            r"kara ?delik", r"pulsar", r"atarca", r"teleskop", r"gözlemevi", r"astronom", r"gökbilim", r"ışık yılı",
            r"parsek", r"kadir", r"tayf", r"güneş sistemi", r"asteroit", r"kuyruklu yıldız", r"meteor", r"yörünge",
            r"samanyolu", r"yıldız kümesi", r"beyaz cüce", r"kırmızı dev", r"anakol", r"ışınım", r"kızılötesi",
            r"uzay teleskobu", r"\bnasa\b", r"\besa\b", r"kuasar", r"kırmızıya kayma", r"güneş kütlesi", r"yıldız"]
ASTRO_EN = [r"constellation", r"galax", r"nebula", r"exoplanet", r"planet", r"supernova", r"black hole", r"pulsar",
            r"telescope", r"observatory", r"astronom", r"light[- ]years?", r"parsecs?", r"apparent magnitude",
            r"spectral (type|class)", r"solar system", r"asteroid", r"comet", r"orbit", r"milky way",
            r"star cluster", r"white dwarf", r"red giant", r"main[- ]sequence", r"luminosity", r"infrared",
            r"quasar", r"redshift", r"solar mass", r"stellar", r"\bstars?\b"]
ASTRO_TR_RE = [re.compile(p, re.I) for p in ASTRO_TR]
ASTRO_EN_RE = [re.compile(p, re.I) for p in ASTRO_EN]

KUYRUK = re.compile(r"\n(Kaynakça|Kaynaklar|Notlar|Dış bağlantılar|Ayrıca bakınız|Konuyla ilgili yayınlar|"
                    r"References|External links|See also|Notes|Further reading|Bibliography)\s*\n", re.I)


def astro_mu(baslik, metin, desen, esik):
    bas = (baslik + "\n" + metin[:3000])
    return sum(1 for p in desen if p.search(bas)) >= esik


def viki_temizle(metin):
    m = KUYRUK.search(metin)
    if m:
        metin = metin[: m.start()]
    metin = re.sub(r"\n{3,}", "\n\n", metin).strip()
    return metin


class Yazici:
    def __init__(self, klasor, ad):
        self.yol = os.path.join(klasor, ad + ".jsonl.gz")
        self.fh = gzip.open(self.yol + ".tmp", "wt", encoding="utf-8", compresslevel=3)
        self.belge = self.kelime = 0

    def yaz(self, metin, **ek):
        self.fh.write(json.dumps({"text": metin, **ek}, ensure_ascii=False) + "\n")
        self.belge += 1
        self.kelime += len(metin.split())

    def kapat(self):
        self.fh.close()
        os.replace(self.yol + ".tmp", self.yol)
        print(f"  → {os.path.basename(self.yol)}: {self.belge:,} belge, {self.kelime:,} kelime", flush=True)
        return {"belge": self.belge, "kelime": self.kelime}


def akis(ad, ayar):
    from datasets import load_dataset
    return load_dataset(ad, ayar, split="train", streaming=True)


def viki_tr(klasor, sinir):
    print("Türkçe Vikipedi…", flush=True)
    genel, astro = Yazici(klasor, "wiki_tr"), Yazici(klasor, "wiki_tr_astro")
    for i, r in enumerate(akis("wikimedia/wikipedia", f"{VIKI_SURUM}.tr")):
        if sinir and i >= sinir:
            break
        if "anlam ayrımı" in r["title"].lower():
            continue
        t = viki_temizle(r["text"])
        if len(t) < 300:
            continue
        hedef = astro if astro_mu(r["title"], t, ASTRO_TR_RE, 4) else genel
        hedef.yaz(f"{r['title']}\n\n{t}", url=r["url"])
    return {"wiki_tr": genel.kapat(), "wiki_tr_astro": astro.kapat()}


def viki_en_astro(klasor, tarama, kelime_siniri):
    print("İngilizce Vikipedi (yalnızca astronomi maddeleri)…", flush=True)
    y = Yazici(klasor, "wiki_en_astro")
    t0 = time.time()
    for i, r in enumerate(akis("wikimedia/wikipedia", f"{VIKI_SURUM}.en")):
        if (tarama and i >= tarama) or (kelime_siniri and y.kelime >= kelime_siniri):
            break
        if i and i % 500_000 == 0:
            print(f"  {i:,} madde tarandı, {y.belge:,} astronomi ({time.time() - t0:.0f} sn)", flush=True)
        if not astro_mu(r["title"], r["text"], ASTRO_EN_RE, 4):
            continue
        t = viki_temizle(r["text"])
        if len(t) >= 300:
            y.yaz(f"{r['title']}\n\n{t}", url=r["url"])
    return {"wiki_en_astro": y.kapat()}


def web_tr(klasor, kelime_siniri):
    print(f"FineWeb-2 Türkçe (~{kelime_siniri:,} kelime)…", flush=True)
    y = Yazici(klasor, "web_tr")
    gorulen = set()
    t0 = time.time()
    for i, r in enumerate(akis("HuggingFaceFW/fineweb-2", "tur_Latn")):
        if y.kelime >= kelime_siniri:
            break
        if i and i % 200_000 == 0:
            print(f"  {i:,} belge, {y.kelime:,} kelime ({time.time() - t0:.0f} sn)", flush=True)
        t = r["text"].strip()
        if len(t) < 400:
            continue
        k = hashlib.md5(re.sub(r"\W+", " ", t[:500].lower()).encode()).digest()[:8]
        if k in gorulen:
            continue
        gorulen.add(k)
        y.yaz(t)
    return {"web_tr": y.kapat()}


def ek(klasor, ek_klasor):
    """Antigravity'nin topladıkları (GOREV.md biçimi): dile göre ek_tr / ek_en."""
    if not ek_klasor or not os.path.isdir(ek_klasor):
        return {}
    print(f"Ek veri: {ek_klasor}", flush=True)
    yz = {"tr": Yazici(klasor, "ek_tr"), "en": Yazici(klasor, "ek_en")}
    gorulen = set()
    for d, alt, fs in os.walk(ek_klasor):
        if "sonra_karar" in d:
            continue
        for f in sorted(fs):
            if not f.endswith((".jsonl", ".jsonl.gz")):
                continue
            op = gzip.open if f.endswith(".gz") else open
            with op(os.path.join(d, f), "rt", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    t, dil = r.get("text", ""), r.get("dil")
                    if dil not in yz or len(t) < 200:
                        continue
                    k = hashlib.md5(t.encode()).digest()[:8]
                    if k in gorulen:
                        continue
                    gorulen.add(k)
                    bas = r.get("baslik")
                    yz[dil].yaz(f"{bas}\n\n{t}" if bas else t, kaynak=r.get("kaynak"))
    return {f"ek_{d}": y.kapat() for d, y in yz.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--web_kelime", type=int, default=600_000_000, help="FineWeb-2'den alınacak kelime")
    ap.add_argument("--en_tarama", type=int, default=0, help="İngilizce Vikipedi'de taranacak madde (0 = hepsi)")
    ap.add_argument("--en_kelime", type=int, default=150_000_000)
    ap.add_argument("--tr_sinir", type=int, default=0, help="Türkçe Vikipedi madde sınırı (0 = hepsi)")
    ap.add_argument("--ek", default="", help="Antigravity'nin ek veri klasörü")
    ap.add_argument("--deneme", action="store_true", help="Kaggle denemesi için küçük derlem")
    ap.add_argument("--atla", default="", help="virgülle: wiki_tr,wiki_en,web_tr")
    a = ap.parse_args()
    if a.deneme:
        a.web_kelime, a.en_tarama, a.tr_sinir = 30_000_000, 300_000, 120_000
    os.makedirs(a.cikti, exist_ok=True)
    atla = set(filter(None, a.atla.split(",")))
    ozet = {}
    t0 = time.time()
    var = lambda ad: os.path.exists(os.path.join(a.cikti, ad + ".jsonl.gz"))  # noqa: E731
    # Daha önce biten kaynak yeniden indirilmez (oturum koparsa kaldığı kaynaktan sürer).
    if "wiki_tr" not in atla and not (var("wiki_tr") and var("wiki_tr_astro")):
        ozet |= viki_tr(a.cikti, a.tr_sinir)
    if "wiki_en" not in atla and not var("wiki_en_astro"):
        ozet |= viki_en_astro(a.cikti, a.en_tarama, a.en_kelime)
    if "web_tr" not in atla and not var("web_tr"):
        ozet |= web_tr(a.cikti, a.web_kelime)
    ozet |= ek(a.cikti, a.ek)
    with open(os.path.join(a.cikti, "derlem_ozet.json"), "w") as fh:
        json.dump(ozet, fh, indent=1)
    print(f"Bitti ({(time.time() - t0) / 60:.0f} dk): {json.dumps(ozet)}")


if __name__ == "__main__":
    main()
    # Hugging Face akışının arka plan iş parçacıkları süreci açık tutabiliyor (Colab'da "Bitti" yazıp
    # kapanmadan beklediği görüldü); dosyalar kapandığı için doğrudan çıkıyoruz.
    sys.stdout.flush()
    os._exit(0)
