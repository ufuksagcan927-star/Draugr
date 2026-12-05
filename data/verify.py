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


def numbers(text):
    out = []
    for m in NUM.finditer(text):
        try:
            vals = _parse(m.group())
            # "%46" / "46%": oran olarak da (0,46) bakılır
            if "%" in text[max(0, m.start() - 2):m.start()] + text[m.end():m.end() + 2]:
                vals += [x / 100 for x in vals]
            out.append((m.group(), vals))
        except ValueError:
            pass
    return out


def _walk(x):
    if isinstance(x, dict):
        for v in x.values():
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
    known |= {abs(v) for v in known}
    bad = []
    for tok, cands in numbers(text):
        ok = False
        for v in cands:
            v = abs(v)
            if v < 10 and v == int(v) and not re.search(r"[.,]\d+$", tok):  # küçük tam sayılar ("2 yıldız") serbest; "0.00" değil
                ok = True
            # yazılan basamak sayısına göre yuvarlama payı: "22" → ±0,5, "0,45" → ±0,005
            m = re.search(r"[.,](\d{1,2})$", tok)
            dec = len(m.group(1)) if m and not re.search(r"\d[.,]\d{3}$", tok) else 0
            for k in known:
                tol = max(0.5 * 10 ** -dec, abs(k) * 0.006) * 1.001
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
    assert check_numbers("Gaia DR3, 2 yıldız", f) == []
    print("verify.py: tamam")
