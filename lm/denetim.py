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

KIMYA = {"mh", "mh_s", "fem", "alpha", "ca", "si", "ti", "mg", "feh"} | {
    f"{e}_fe" for e in ("ni", "cr", "ti", "si", "mn", "ca", "v", "co", "sc", "mg", "na", "c", "cu", "k", "y", "n",
                        "zn", "al", "ba", "o")}  # son ikisi: Poltergeist tahmini (kartta "pg" altında)

# (ad, cevapta arandığı kalıp, kartta en az biri bulunması gereken anahtarlar)
KONULAR = [
    ("takimyildiz", r"takımyıldızında|constellation [A-Z]", {"con"}),
    ("kimya", r"\[M/H\]|\[[A-Z][a-z]?/Fe\]|metal|Kimyasal yapı|element oranları|Chemical make-up|element ratios", KIMYA),
    ("evrim", r"FLAME|evrim modeli \(|evolution model \(", {"lumf", "mass", "age"}),
    ("kutle", r"Güneş kütlesi|solar mass", {"mass", "kutle_milyar", "sfr", "m", "lm", "lhi", "yoldas"}),
    ("yas", r"milyar yıllık bir yaş|age of about", {"age"}),
    ("yaricap", r"yarıçapı|radius", {"rad", "yaricap_yaysn", "rs_km"}),
    ("poltergeist", r"Poltergeist", {"pg"}),
    ("phobetor", r"Phobetor", {"kaynak"}),
    ("hiz", r"yaklaşıyor|uzaklaşıyor|approaching us|moving away from us|km/s", {"rv", "z"}),
    ("es", r"RUWE|eşi olabilir|unseen companion", {"ruwe"}),
    ("degisken", r"parlaklığında değişim|changes in this star's brightness", {"var"}),
    ("uzaklik", r"ışık yılı|light years?\b|parsek|parsecs?\b", {"dist_ly", "dist_pc", "ly", "d", "z", "lb", "size_ly"}),
]

# Kartta veri varken söylenmemesi gereken "yok" cümleleri (sohbet_verisi.YOK ile aynı metinler)
YOKLAR = [
    (r"güvenilir bir uzaklık ölçümü yok|no reliable distance", {"dist_ly", "dist_pc"}),
    (r"cisim için bir uzaklık ölçümü yok|no distance for this object", {"ly", "d"}),
    (r"cismin kütlesi yok|no mass for this object", {"m", "mass", "lm"}),
    (r"cismin yaşı yok|no age for this object", {"age"}),
    (r"ölçülmüş bir yüzey sıcaklığı yok|no measured surface temperature", {"teff"}),
    (r"yarıçapı için bir ölçüm yok|has no radius", {"rad"}),
    (r"kütle değeri yok|gives no mass", {"mass"}),
    (r"yıldızın yaşı yok|gives no age", {"age"}),
    (r"kimyasal yapıya dair bir ölçüm yok|no measurement of its chemical", KIMYA),
    (r"dikine hız ölçümü yok|no radial velocity", {"rv"}),
    (r"değişen yıldız işareti yok|does not flag it as a variable", {"var"}),
    (r"takımyıldızı yazmıyor|does not give this star's constellation", {"con"}),
    (r"eşe işaret eden bir bulgu yok|points to an unseen companion", set()),
    (r"kartta Poltergeist tahmini yok|no Poltergeist estimate", {"pg"}),
    (r"kart bunu söylemiyor|the card doesn't say", set()),
    (r"uzaklık tahmini yok|no distance estimate", {"z"}),
    (r"kütle tahmini yok|no mass estimate", {"kutle_milyar"}),
]

EN = {"the", "is", "its", "it", "you", "are", "about", "as", "in", "of", "and", "this", "than", "times",
      "star", "light", "years", "sun's", "looking", "gives", "card", "has", "no", "does", "not", "away", "rich",
      "how", "what", "what's", "which", "why", "who", "do", "can", "much", "many", "far", "hot", "big", "old",
      "temperature", "distance", "size", "brightness", "colour", "color", "metallicity", "tell", "me", "hello", "hi",
      "hey", "good", "evening", "morning", "describe", "summarise", "give", "write", "recommend", "joke", "weather"}
TR = {"bu", "bir", "ve", "yok", "kartta", "yıldız", "yıldızın", "yaklaşık", "uzakta", "katı", "göre",
      "ne", "kaç", "mı", "mi", "mu", "mü", "kadar", "nasıl", "hangi", "var", "yıldızı", "neyden", "çift",
      "uzak", "uzaklığı", "sıcak", "sıcaklığı", "adı", "rengi", "boyutu", "anlat", "merhaba", "selam", "neden",
      "parlak", "parsek", "kelvin", "renk", "biçimi", "bunlar", "kesin"}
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


# ---- Konu dışı sorular -------------------------------------------------------------------
# Model yalnızca kart sohbeti gördü; "Merhaba" ya da "Türkiye'nin başkenti" gibi sorulara kartla
# ilgisiz bir cümle döndürüyor. Bu yüzden soru yıldızla ilgili değilse model hiç çalıştırılmaz.
SELAM = re.compile(r"^\W*(merhaba|selam|selamlar|günaydın|iyi (akşamlar|günler|geceler)|nasılsın|naber|kimsin|sen kimsin|"
                   r"hello|hi|hey|good (morning|evening)|how are you|who are you)\b", re.I)
YILDIZ = re.compile(
    r"yıldız|kart|uzak|ışı|sıcak|derece|kelvin|parla|kadir|büyük|boyut|yarıçap|kütle|ağır|yaş|metal|kimya|neyden|oluş|"
    r"yaklaş|hız|\beşi\b|çift|değiş|takımyıldız|tayf|\btürü?\b|görebil|görün|görül|gökyüzü|çıplak göz|"
    r"^\W*anlat\b|, anlat|(yıldızı|cismi|bunu|kartı) anlat|özetle|bahset|\badı\b|adını|isim|güneş|nasıl bir|"
    r"ne biliniyor|^\W*(bu|bu cisim) ne\b|^\W*ne bu\b|içinde ne|parsek|rengi|"
    r"gezegen|patla|renk|kırmızı|mavi|teleskop|gitmek|ulaş|kara delik|galaksi|kuasar|bulutsu|küme|sarmal|cisim|"
    r"nesne|poltergeist|phobetor|çekim|log g|ölçüm|tahmin|kesin|biçim|şekl|sonunda ne|"
    r"\bstar|\bcard|\bfar\b|distance|light|\bhot|temperature|bright|magnitude|\bbig|size|radius|mass|\bold\b|"
    r"\bage\b|luminos|metal|made of|chemical|moving|velocity|companion|binary|variable|constellation|spectral|\btype|"
    r"\bsee\b|naked eye|visible|\bsky|describe|summar|called|named|\bname\b|tell me about|tell me more|tell me what|"
    r"\bsun\b|what kind|what is known|^\W*what is this|what's in it|parsec|planet|explode|colou?r|telescope|"
    r"\blife\b|black hole|galax|quasar|nebula|cluster|spiral|object|spectrum|gravity|estimate|measured|values|"
    r"numbers|shape|look like|\bform|get there|redshift|kırmızıya kay|travel|what will happen|become|"
    r"pulsar|magnetar|nötron|dönüyor|dönme|spin|olay ufku|horizon|yoldaş|keşf|discover|süpernova|supernova|kalıntı|"
    r"remnant|radyo|radio|üye|member|neutron|manyetik|magnetic|enerji|energy|dolunay|full moon|samanyolu|milky way|"
    r"aydınlat|light up|glow|parlat|ortasında|middle", re.I)


def konu_disi(soru):
    """None: yıldız sorusu. Yoksa kullanıcıya gösterilecek hazır cevap."""
    tr = dil(soru) == "tr"
    if YILDIZ.search(soru):
        return None
    if SELAM.search(soru):
        return ("Merhaba! Ben Draugr. Karttaki yıldızı ya da gök cismini anlatabilirim: uzaklığını, büyüklüğünü ya da "
                "ne olduğunu sorabilirsin." if tr else
                "Hello! I'm Draugr. I can tell you about the star or object on this card: ask how far away or how big "
                "it is, or what it is.")
    return ("Ben yalnızca bu karttaki yıldız ya da gök cismi hakkında konuşabiliyorum. Örneğin \"Ne kadar uzak?\" ya da "
            "\"Bu ne?\" diye sorabilirsin." if tr else
            "I can only talk about the star or object on this card. You could ask, for example, \"How far away is it?\" "
            "or \"What is this?\"")
