"""Cevabın karta uygunluğu: verify.py'nin yakalamadığı sayısız hatalar.

verify.py yalnızca sayılara bakar. Bu modül cevaptaki şunları da denetler:
  - dil: Türkçe soruya İngilizce cümle (ya da tersi) karışmış mı;
  - parantez: açılan her parantez kapanmış mı (yarım kalmış cümle belirtisi);
  - konu dayanağı: cevap kartta hiç olmayan bir konudan söz ediyor mu
    (örneğin kartta kimyasal ölçüm yokken "[M/H] = 0.00");
  - yanlış "yok": kartta uzaklık varken "uzaklık ölçümü yok" demek gibi.

    sorunlar(cevap, soru, facts) → [] ise cevap temiz.
"""
import re

KIMYA = {"mh", "mh_s", "fem", "alpha", "ca", "si", "ti", "mg"}

# (ad, cevapta arandığı kalıp, kartta en az biri bulunması gereken anahtarlar)
KONULAR = [
    ("takimyildiz", r"takımyıldızında|constellation [A-Z]", {"con"}),
    ("kimya", r"\[M/H\]|\[[A-Z][a-z]?/Fe\]|metal|Kimyasal yapı|element oranları|Chemical make-up|element ratios", KIMYA),
    ("evrim", r"FLAME|evrim modeli \(|evolution model \(", {"lumf", "mass", "age"}),
    ("kutle", r"Güneş kütlesi|solar mass", {"mass"}),
    ("yas", r"milyar yıllık|billion years", {"age"}),
    ("yaricap", r"yarıçapı|radius", {"rad"}),
    ("hiz", r"yaklaşıyor|uzaklaşıyor|approaching us|moving away from us|km/s", {"rv"}),
    ("es", r"RUWE|eşi olabilir|unseen companion", {"ruwe"}),
    ("degisken", r"parlaklığında değişim|changes in this star's brightness", {"var"}),
    ("uzaklik", r"ışık yılı|light years?\b|parsek|parsecs?\b", {"dist_ly", "dist_pc"}),
]

# Kartta veri varken söylenmemesi gereken "yok" cümleleri (sohbet_verisi.YOK ile aynı metinler)
YOKLAR = [
    (r"güvenilir bir uzaklık ölçümü yok|no reliable distance", {"dist_ly", "dist_pc"}),
    (r"ölçülmüş bir yüzey sıcaklığı yok|no measured surface temperature", {"teff"}),
    (r"yarıçapı için bir ölçüm yok|has no radius", {"rad"}),
    (r"kütle değeri yok|gives no mass", {"mass"}),
    (r"yıldızın yaşı yok|gives no age", {"age"}),
    (r"kimyasal yapıya dair bir ölçüm yok|no measurement of its chemical", KIMYA),
    (r"dikine hız ölçümü yok|no radial velocity", {"rv"}),
    (r"değişen yıldız işareti yok|does not flag it as a variable", {"var"}),
    (r"takımyıldızı yazmıyor|does not give this star's constellation", {"con"}),
    (r"eşe işaret eden bir bulgu yok|points to an unseen companion", set()),
]

EN = {"the", "is", "its", "it", "you", "are", "about", "as", "in", "of", "and", "this", "than", "times",
      "star", "light", "years", "sun's", "looking", "gives", "card", "has", "no", "does", "not", "away", "rich"}
TR = {"bu", "bir", "ve", "yok", "kartta", "yıldız", "yıldızın", "yaklaşık", "uzakta", "katı", "göre",
      "ne", "kaç", "mı", "mi", "mu", "mü", "kadar", "nasıl", "hangi", "var", "yıldızı", "neyden", "çift"}
TR_HARF = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
TR_OZEL = re.compile(r"[ğışĞİŞ]")  # ö, ü, ç yabancı yıldız adlarında da geçer (Boötes)


def anahtarlar(facts, out=None):
    out = set() if out is None else out
    if isinstance(facts, dict):
        for k, v in facts.items():
            if v is not None and v != "":
                out.add(k)
            anahtarlar(v, out)
    return out


def _metinler(facts):
    """Karttaki yazı değerleri (yıldız adı gibi): dil denetiminde sayılmaz."""
    if isinstance(facts, dict):
        for v in facts.values():
            yield from _metinler(v)
    elif isinstance(facts, str):
        yield facts


def dil(metin):
    kel = re.findall(r"[^\W\d_]+(?:'[a-z]+)?", metin.lower())
    tr = sum(k in TR for k in kel) + 2 * len(TR_HARF.findall(metin))
    en = sum(k in EN for k in kel)
    return "tr" if tr >= en else "en"


def sorunlar(cevap, soru, facts):
    var = anahtarlar(facts)
    if not re.fullmatch(r"[A-Z][A-Za-z]{2}", str(facts.get("con", ""))):
        var.discard("con")  # bazı kartlarda takımyıldız alanı bozuk ("372"); şablon da onu yok sayar
    s = []
    temiz = cevap
    for m in _metinler(facts):
        if len(m) > 1:
            temiz = temiz.replace(m, " ")
    hedef = dil(soru)
    kel = re.findall(r"[^\W\d_]+(?:'[a-z]+)?", temiz.lower())
    if hedef == "tr" and sum(k in EN for k in kel) >= 3:
        s.append("dil: Türkçe cevapta İngilizce")
    if hedef == "en" and (TR_OZEL.search(temiz) or sum(k in TR for k in kel) >= 2):
        s.append("dil: İngilizce cevapta Türkçe")
    for a, b in ("()", "[]"):
        if cevap.count(a) != cevap.count(b):
            s.append("parantez kapanmamış")
            break
    for cumle in re.split(r"(?<=[.!?])\s+|\n", cevap):
        if any(re.search(p, cumle) for p, _ in YOKLAR):
            continue
        for ad, p, gerek in KONULAR:
            if re.search(p, cumle) and not (gerek & var):
                s.append(f"kartta olmayan konu: {ad}")
    for p, gerek in YOKLAR:
        if re.search(p, cevap) and (gerek & var):
            s.append("kartta olan bir şeye 'yok' dedi")
    return s
