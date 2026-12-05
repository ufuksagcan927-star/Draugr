"""Uydurma sayı denetimi: bir anlatımdaki her sayı girdide (facts ya da şablon anlatım) var mı?

Draugr'un kuralı: ölçülmemiş hiçbir değer yazılmaz. Dil modelinin yazdığı metindeki sayılar,
Türkçe (1.234,5) ve İngilizce (1,234.5) biçimleri çözülerek girdideki sayılarla karşılaştırılır.
Girdide olmayan (yuvarlama payını aşan) her sayı listelenir; liste boşsa metin geçer.
"""
import json
import re

NUM = re.compile(r"[-−]?\d{1,3}(?:[.,]\d{3})+(?![\d])(?:[.,]\d+)?|[-−]?\d+(?:[.,]\d+)?")


def _parse(tok):
    t = tok.replace("−", "-")
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", t):      # 1.234,5 (TR)
        return [float(t.replace(".", "").replace(",", "."))]
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):      # 1,234.5 (EN)
        return [float(t.replace(",", ""))]
    if "," in t:                                               # 0,45 (TR) ya da 1,234 (EN binlik)
        return [float(t.replace(",", ".")), float(t.replace(",", ""))]
    if re.fullmatch(r"-?\d{1,3}\.\d{3}", t):                    # 10.014: TR binlik ya da EN ondalık
        return [float(t), float(t.replace(".", ""))]
    return [float(t)]


def numbers(text, konum=False):
    """[(yazılış, olası değerler)]; konum=True ise yazılışın başladığı yer de döner."""
    out = []
    for m in NUM.finditer(text):
        try:
            vals = _parse(m.group())
            # "%46" / "46%" yalnızca oran olarak (0,46) okunur: "~%5" çıplak 5 gibi sayılmaz
            # (yoksa mutlak kadir -5,1 ile eşleşip geçerdi). Girdideki *_pct alanları da orana çevrilir.
            if "%" in text[max(0, m.start() - 2):m.start()] + text[m.end():m.end() + 2]:
                vals = [x / 100 for x in vals]
            out.append((m.group(), vals, m.start()) if konum else (m.group(), vals))
        except ValueError:
            pass
    return out


def _walk(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if str(k).endswith("_pct") and isinstance(v, (int, float)) and not isinstance(v, bool):
                yield float(v) / 100
            yield from _walk(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _walk(v)
    elif isinstance(x, bool):
        return
    elif isinstance(x, (int, float)):
        yield float(x)
    elif isinstance(x, str):
        for _, vals in numbers(x):
            yield from vals


def check_numbers(text, facts, template=""):
    """Metinde olup girdide olmayan sayıları döndürür (boş liste = geçti)."""
    if isinstance(facts, str):
        facts = json.loads(facts)
    known = set(_walk(facts)) | set(_walk(template))
    # Eksi işaretli değerler ("yaklaşıyor: saniyede 12,3 km" için rv = -12,3) işaretsiz yazılabilir; ancak
    # ondalıksız küçük bir sayı ("5 kat") mutlak kadir -5,1 gibi bir değerle işaretsiz eşleşmez.
    isaretsiz = {abs(v) for v in known if v < 0}
    bad = []
    for tok, cands, bas in numbers(text, konum=True):
        ok = False
        # Ad parçası olan küçük sayılar ("Gaia DR3", "M2") serbest. Tek başına duran küçük sayılar
        # ("~%5", "3 kat", "0.00") ise ölçüm gibi okunur, girdide olmalıdır.
        ad_parcasi = bas > 0 and text[bas - 1].isalpha()
        yuzde = "%" in text[max(0, bas - 2):bas] + text[bas + len(tok):bas + len(tok) + 2]
        for v in cands:
            if ad_parcasi and v < 10 and v == int(v):
                ok = True
            # yazılan basamak sayısına göre yuvarlama payı: "22" → ±0,5, "0,45" → ±0,005
            m = re.search(r"[.,](\d{1,2})$", tok)
            dec = len(m.group(1)) if m and not re.search(r"\d[.,]\d{3}$", tok) else 0
            aday = known if (dec == 0 and abs(v) < 10) else known | isaretsiz
            for k in aday:
                tol = max(0.5 * 10 ** -dec / (100 if yuzde else 1), abs(k) * 0.006) * 1.001
                if abs(v - k) <= tol or (v < 1 and abs(v - k) <= 0.005 * 1.001):
                    ok = True
                    break
            if ok:
                break
        if not ok:
            bad.append(tok)
    return bad


if __name__ == "__main__":
    f = {"plx": 7.63, "derived": {"dist_ly": 427.5, "teff": 3600}}
    assert check_numbers("Yaklaşık 427 ışık yılı uzakta, sıcaklığı 3.600 K.", f) == []
    assert check_numbers("About 427.5 light years away; 3,600 K.", f) == []
    assert check_numbers("Kütlesi 12,3 Güneş kütlesi.", f) == ["12,3"]
    assert check_numbers("[M/H] = 0.00", f) == ["0.00"]
    assert check_numbers("Gaia DR3 fotometri", f) == []
    assert check_numbers("Güneş'in yalnızca ~%5'i kadar ışık", f) == ["5"]
    assert check_numbers("3 kat büyük", f) == ["3"]
    b = {"derived": {"absmag": -5.137, "lum_v_sun": 9704, "dist_err_pct": 21.5}}
    assert check_numbers("It gives off only ~5% of the Sun's visible light.", b) == ["5"]
    assert check_numbers("about 970 times the Sun's visible light", b) == ["970"]
    assert check_numbers("(ölçüm belirsizliği yüksek, ±%21); 9.704 katı, ≈ -5,14", b) == []
    assert check_numbers("about 5 times the Sun's light", b) == ["5"]
    assert check_numbers("Bize yaklaşıyor: saniyede 12,3 km", {"rv": -12.3}) == []
    print("verify.py: tamam")
