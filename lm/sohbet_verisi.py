"""Yıldız kartlarından sohbet (soru-cevap) verisi üretir.

Her kart için Türkçe ve İngilizce sohbetler yazılır. Cevaplar kartın şablon anlatımındaki cümlelerden
alınır (src/draugr.js'in yazdığı, doğrulanmış cümleler), hiçbir sayı uydurulmaz. Kartta olmayan bir şey
sorulursa cevap "kartta yok" der: model boşluğu tahminle doldurmamayı da öğrenir.
Her cevap data/verify.py'den, modelin göreceği girdiye (kart) karşı geçirilir; geçmeyen sohbet atılır.

    python lm/sohbet_verisi.py --kartlar lm/veri/kartlar --cikti out/sohbet
"""
import argparse
import gzip
import json
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
from verify import check_numbers  # noqa: E402

# Modelin gördüğü özel işaretler (tokenizer'da tek parça)
KART, SORU, CEVAP, SON = "<|kart|>", "<|soru|>", "<|cevap|>", "<|son|>"


def yuvarla(x):
    """Kart sayısını 4 anlamlı basamağa indirir (girdi kısa kalsın)."""
    if isinstance(x, bool) or not isinstance(x, float):
        return x
    if x == 0 or not math.isfinite(x):
        return x
    r = round(x, 3 - int(math.floor(math.log10(abs(x)))))
    return int(r) if r == int(r) and abs(r) >= 1000 else r


def kart_girdisi(facts):
    """facts → modelin girdisi (kısa JSON) ve doğrulamada kullanılan sözlük."""
    def gez(v):
        if isinstance(v, dict):
            return {k: gez(x) for k, x in v.items() if k != "origin"}
        return yuvarla(v)
    f = gez(facts)
    return json.dumps(f, ensure_ascii=False, separators=(",", ":")), f


# Cümle → konu. Türkçe cümleye bakılır; İngilizce karşılığı aynı sıradadır.
KURALLAR = [
    ("kimlik", r"^Şu an baktığın"),
    ("takimyildiz", r"takımyıldızında yer alıyor"),
    ("parlaklik", r"parlaklığı .*kadir"),
    ("uzaklik", r"ışık yılı .*uzakta|Paralaks ölçümünün hata payı"),
    ("isik_yolu", r"yola çıktı"),
    ("tur", r"^Tayf türü"),
    ("sicaklik", r"^Yüzey sıcaklığı"),
    ("yaricap", r"yarıçapı"),
    ("evrim", r"evrim modeli"),
    ("mutlak", r"mutlak kadiri"),
    ("kimya", r"^Kimyasal yapı|element oranları"),
    ("hiz", r"^Bize (yaklaşıyor|uzaklaşıyor)"),
    ("es", r"RUWE|eşi olabilir"),
    ("degisken", r"parlaklığında değişim"),
]
TR_BOL = re.compile(r"(?<=[.)])\s+(?=[A-ZÇĞİÖŞÜ\[])")
EN_BOL = re.compile(r"(?<=[.)])\s+(?=[A-Z\[])")


def cumleler(kart):
    """[(konular, tr_cümle, en_cümle)]; TR/EN cümle sayısı tutmazsa satır bütün alınır."""
    out = []
    for a, b in zip(kart["narration_tr"].split("\n"), kart["narration_en"].split("\n")):
        sa, sb = TR_BOL.split(a), EN_BOL.split(b)
        if len(sa) != len(sb):
            sa, sb = [a], [b]
        for x, y in zip(sa, sb):
            konular = {k for k, p in KURALLAR if re.search(p, x)}
            if "evrim" in konular:
                konular.discard("evrim")
                if "ışınım gücü" in x:
                    konular.add("isinim")
                if "kütle" in x:
                    konular.add("kutle")
                if "yaş" in x:
                    konular.add("yas")
            if "mutlak" in konular:
                konular |= {"isinim"}
            if "parlaklik" in konular and "görül" in x:
                konular.add("gorunurluk")
            out.append((konular or {"diger"}, x, y))
    return out


SORULAR = {
    "kimlik": (["Bu hangi yıldız?", "Yıldızın adı ne?", "Bu yıldız hangisi?"],
               ["Which star is this?", "What is this star called?", "What star am I looking at?"]),
    "takimyildiz": (["Hangi takımyıldızda?", "Bu yıldız hangi takımyıldızda yer alıyor?"],
                    ["Which constellation is it in?", "In what constellation is this star?"]),
    "parlaklik": (["Ne kadar parlak görünüyor?", "Parlaklığı ne kadar?", "Kaç kadir?"],
                  ["How bright does it look?", "What is its magnitude?", "How bright is it?"]),
    "gorunurluk": (["Çıplak gözle görebilir miyim?", "Gökyüzünde görmek için ne lazım?"],
                   ["Can I see it with the naked eye?", "What do I need to see it?"]),
    "uzaklik": (["Bu yıldız ne kadar uzak?", "Bize uzaklığı ne kadar?", "Kaç ışık yılı uzakta?"],
                ["How far away is this star?", "What is its distance?", "How many light years away is it?"]),
    "isik_yolu": (["Işığı bize ne zaman yola çıktı?", "Gördüğüm ışık ne kadar eski?"],
                  ["When did its light leave the star?", "How old is the light I am seeing?"]),
    "tur": (["Tayf türü ne?", "Bu nasıl bir yıldız?", "Hangi tür yıldız?"],
            ["What is its spectral type?", "What kind of star is it?", "What type of star is this?"]),
    "sicaklik": (["Yüzey sıcaklığı kaç derece?", "Ne kadar sıcak?", "Sıcaklığı ne?"],
                 ["What is its surface temperature?", "How hot is it?", "What temperature is it?"]),
    "yaricap": (["Ne kadar büyük?", "Yarıçapı ne kadar?", "Güneş'ten büyük mü?"],
                ["How big is it?", "What is its radius?", "Is it bigger than the Sun?"]),
    "kutle": (["Kütlesi ne kadar?", "Güneş'e göre ne kadar ağır?"],
              ["What is its mass?", "How massive is it compared with the Sun?"]),
    "yas": (["Kaç yaşında?", "Bu yıldız ne kadar yaşlı?"],
            ["How old is it?", "What is the age of this star?"]),
    "isinim": (["Ne kadar ışık yayıyor?", "Işınım gücü ne kadar?", "Güneş'ten parlak mı?"],
               ["How much light does it give off?", "What is its luminosity?", "Is it more luminous than the Sun?"]),
    "kimya": (["Neyden oluşuyor?", "Kimyasal yapısı nasıl?", "Metal bolluğu ne kadar?"],
              ["What is it made of?", "What is its chemical make-up?", "How metal-rich is it?"]),
    "hiz": (["Bize yaklaşıyor mu, uzaklaşıyor mu?", "Dikine hızı ne?"],
            ["Is it moving towards us or away?", "What is its radial velocity?"]),
    "es": (["Bir eşi var mı?", "Çift yıldız mı?"],
           ["Does it have a companion?", "Is it a binary star?"]),
    "degisken": (["Parlaklığı değişiyor mu?", "Değişen bir yıldız mı?"],
                 ["Does its brightness change?", "Is it a variable star?"]),
}
ANLAT = (["Bu yıldızı anlat.", "Bana bu yıldızdan bahset.", "Bu yıldız hakkında ne biliniyor?", "Kartı özetle."],
         ["Tell me about this star.", "Describe this star.", "What is known about this star?", "Summarise the card."])
YOK = {
    "takimyildiz": ("Kartta bu yıldızın takımyıldızı yazmıyor.", "The card does not give this star's constellation."),
    "uzaklik": ("Kartta bu yıldız için güvenilir bir uzaklık ölçümü yok; tahmin yürütmüyorum.",
                "The card has no reliable distance for this star, so I won't guess one."),
    "sicaklik": ("Kartta ölçülmüş bir yüzey sıcaklığı yok.", "The card has no measured surface temperature."),
    "yaricap": ("Kartta bu yıldızın yarıçapı için bir ölçüm yok.", "The card has no radius for this star."),
    "kutle": ("Kartta kütle değeri yok; uydurmak istemem.", "The card gives no mass, and I won't make one up."),
    "yas": ("Kartta bu yıldızın yaşı yok. Yaş doğrudan ölçülemez, ancak bir evrim modeliyle hesaplanır; bu kartta o hesap yok.",
            "The card gives no age. Ages can't be measured directly, only calculated with an evolution model, and this card has none."),
    "kimya": ("Kartta kimyasal yapıya dair bir ölçüm yok.", "The card has no measurement of its chemical make-up."),
    "hiz": ("Kartta dikine hız ölçümü yok.", "The card has no radial velocity measurement."),
    "es": ("Kartta görünmeyen bir eşe işaret eden bir bulgu yok.", "Nothing on the card points to an unseen companion."),
    "degisken": ("Kartta değişen yıldız işareti yok.", "The card does not flag it as a variable star."),
}


def sohbet_yaz(girdi, turlar):
    s = f"{KART}{girdi}\n"
    for q, a in turlar:
        s += f"{SORU}{q}\n{CEVAP}{a}{SON}\n"
    return s


def kart_sohbetleri(kart, rng, n_soru=2):
    girdi, f = kart_girdisi(kart["facts"])
    cs = cumleler(kart)
    var = {}
    for konular, tr, en in cs:
        for k in konular:
            var.setdefault(k, ([], []))
            var[k][0].append(tr)
            var[k][1].append(en)
    eksik = [k for k in YOK if k not in var]
    out = []
    for d in (0, 1):
        dil = "tr" if d == 0 else "en"
        tam = kart["narration_tr"] if d == 0 else kart["narration_en"]
        tur = [(rng.choice(ANLAT[d]), tam)]
        if rng.random() < 0.3 and var:
            k = rng.choice(sorted(var))
            if k in SORULAR:
                tur.append((rng.choice(SORULAR[k][d]), " ".join(var[k][d])))
        out.append((dil, "anlat", tur))
        for _ in range(n_soru):
            secilen = rng.sample(sorted(k for k in var if k in SORULAR), min(len(var), rng.randint(1, 3)))
            tur = [(rng.choice(SORULAR[k][d]), " ".join(var[k][d])) for k in secilen if k in SORULAR]
            if eksik and rng.random() < 0.25:
                k = rng.choice(eksik)
                tur.insert(rng.randint(0, len(tur)), (rng.choice(SORULAR[k][d]), YOK[k][d]))
            if tur:
                out.append((dil, "soru", tur))
    sonuc, red = [], 0
    for dil, tip, tur in out:
        if any(check_numbers(a, f) for _, a in tur):
            red += 1
            continue
        sonuc.append({"id": kart["id"], "dil": dil, "tip": tip, "kart": girdi,
                      "mesajlar": [{"soru": q, "cevap": a} for q, a in tur],
                      "metin": sohbet_yaz(girdi, tur)})
    return sonuc, red


def oku(yol):
    op = gzip.open if yol.endswith(".gz") else open
    with op(yol, "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kartlar", required=True, help="train/val/test.jsonl(.gz) olan klasör")
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--soru", type=int, default=2, help="kart ve dil başına soru-cevap sohbeti")
    ap.add_argument("--tohum", type=int, default=7)
    a = ap.parse_args()
    os.makedirs(a.cikti, exist_ok=True)
    rng = random.Random(a.tohum)
    for bolum in ("train", "val", "test"):
        yol = next((os.path.join(a.kartlar, bolum + u) for u in (".jsonl.gz", ".jsonl")
                    if os.path.exists(os.path.join(a.kartlar, bolum + u))), None)
        if not yol:
            continue
        n = red = 0
        with open(os.path.join(a.cikti, bolum + ".jsonl"), "w", encoding="utf-8") as fo:
            for kart in oku(yol):
                ss, r = kart_sohbetleri(kart, rng, a.soru)
                red += r
                for s in ss:
                    fo.write(json.dumps(s, ensure_ascii=False) + "\n")
                    n += 1
        print(f"{bolum}: {n} sohbet yazıldı, {red} sohbet verify.py'den geçemedi ve atıldı")


if __name__ == "__main__":
    main()
