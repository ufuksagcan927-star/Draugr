"""Eğitilmiş Draugr ile konuşma ve doğruluk ölçümü.

Her cevap data/verify.py'den ve lm/denetim.py'den geçirilir: cevapta kartta olmayan bir sayı, kartta
olmayan bir konu, soruyla aynı dilde olmayan bir cümle ya da kapanmamış bir parantez varsa cevap atılır ve
yeniden üretilir; birkaç denemede de geçmezse model "doğrulanmış bir cevap üretemedim" der. Yani kullanıcıya
uydurma sayı hiç gösterilmez.

    python lm/sohbet.py --model model_sohbet.pt --sp draugr_sp.model --olc out/sohbet/test.jsonl --n 500
    python lm/sohbet.py --model model_sohbet.pt --sp draugr_sp.model --kart '{"teff":5772,...}' --soru "Ne kadar sıcak?"
"""
import argparse
import json
from collections import Counter
import os
import random
import re
import sys

import torch

KOK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "..", "data"))
from model import GPT, Ayar  # noqa: E402
from ortak import CEVAP, KART, SON, SORU  # noqa: E402
from verify import check_numbers  # noqa: E402
from denetim import dil, konu_disi, ozet_duzelt, sorunlar  # noqa: E402


class Draugr:
    def __init__(self, model_yolu, sp_yolu, cihaz=None):
        import sentencepiece as spm
        self.cihaz = cihaz or ("cuda" if torch.cuda.is_available() else "cpu")
        d = torch.load(model_yolu, map_location=self.cihaz, weights_only=False)
        self.model = GPT(Ayar(**d["ayar"])).to(self.cihaz).eval()
        self.model.load_state_dict(d["model"])
        self.sp = spm.SentencePieceProcessor(model_file=sp_yolu)
        self.son = self.sp.piece_to_id(SON)

    def _uret(self, onceki, sicaklik, n=600):
        ids = torch.tensor([onceki], device=self.cihaz)
        with torch.autocast(self.cihaz, dtype=torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16) if self.cihaz == "cuda" else torch.no_grad():
            out = self.model.uret(ids, n, sicaklik=sicaklik, dur=self.son)
        yeni = out[0, len(onceki):].tolist()
        if self.son in yeni:
            yeni = yeni[: yeni.index(self.son)]
        return self.sp.decode(yeni).strip()

    def onek(self, kart, gecmis, soru):
        ids = self.sp.encode(f"{KART}{kart}\n")
        for q, c in gecmis:
            ids += self.sp.encode(f"{SORU}{q}\n{CEVAP}") + self.sp.encode(f"{c}{SON}") + self.sp.encode("\n")
        return ids + self.sp.encode(f"{SORU}{soru}\n{CEVAP}")

    @staticmethod
    def nedenler(c, soru, facts, esitte="tr"):
        """Cevabın denetimden geçmeme nedenleri (boş = geçti)."""
        b = check_numbers(c, facts, sabit())
        return ([f"kartta olmayan sayı: {', '.join(b)}"] if b else []) + sorunlar(c, soru, facts, esitte)

    def cevapla(self, kart, soru, gecmis=(), deneme=4, sicaklik=0.0, esitte="tr"):
        """kart: modelin gördüğü kart (JSON dizesi). Döner: (cevap, doğrulandı_mı, deneme_sayısı)."""
        facts = json.loads(kart)
        hazir = konu_disi(soru, gecmis=bool(gecmis), esitte=esitte)
        if hazir:  # selam ya da yıldızla ilgisiz soru: model çalıştırılmaz
            return hazir, True, 0
        onek = self.onek(kart, gecmis, soru)
        for i in range(deneme):
            c = ozet_duzelt(self._uret(onek, sicaklik if i == 0 else max(sicaklik, 0.7)), facts)
            if not self.nedenler(c, soru, facts, esitte):
                return c, True, i + 1
        return ("Bu soruya kartla doğrulanmış bir cevap üretemedim." if dil(soru, esitte) == "tr" else
                "I couldn't produce an answer that the card supports."), False, deneme


def sabit():
    """Şablonların kullandığı sabitler (Voyager hızı, Güneş'in sıcaklığı…): eğitim verisi bunlarla doğrulandı."""
    import sohbet2
    return sohbet2.SABIT


def sayilar(t):
    return set(re.findall(r"\d+(?:[.,]\d+)*", t))


def olc(dr, yol, n, tohum=0, hatalar=None):
    satirlar = open(yol, encoding="utf-8").read().splitlines()
    random.Random(tohum).shuffle(satirlar)
    sonuc = {"soru": 0, "ilk_denemede_dogrulandi": 0, "dogrulandi": 0, "birebir": 0, "sayilar_tam": 0}
    konu_say, konu_hata, neden_say = Counter(), Counter(), Counter()
    fh = open(hatalar, "w", encoding="utf-8") if hatalar else None
    for line in satirlar[:n]:
        r = json.loads(line)
        gecmis = []
        for m in r["mesajlar"]:
            c, ok, k = dr.cevapla(r["kart"], m["soru"], gecmis, esitte=r.get("dil", "tr"))
            konu = f'{r.get("tur", "?")}:{m.get("konu", "?")}'
            konu_say[konu] += 1
            if not (ok and k <= 1):
                konu_hata[konu] += 1
                # ilk deneme (sıcaklık 0, aynı çıktı) ve denetimden geçmeme nedenleri
                ilk = dr._uret(dr.onek(r["kart"], gecmis, m["soru"]), 0.0)
                ned = dr.nedenler(ilk, m["soru"], json.loads(r["kart"]), r.get("dil", "tr"))
                for x in ned:
                    neden_say[x.split(":")[0]] += 1
                if fh:
                    fh.write(json.dumps({"id": r.get("id"), "konu": konu, "soru": m["soru"], "beklenen": m["cevap"],
                                         "ilk": ilk, "nedenler": ned, "son": c, "gecti": ok, "kart": r["kart"]},
                                        ensure_ascii=False) + "\n")
            sonuc["soru"] += 1
            sonuc["dogrulandi"] += ok
            sonuc["ilk_denemede_dogrulandi"] += ok and k == 1
            sonuc["birebir"] += c.strip() == m["cevap"].strip()
            sonuc["sayilar_tam"] += sayilar(m["cevap"]) <= sayilar(c)
            gecmis.append((m["soru"], m["cevap"]))
    s = sonuc["soru"]
    print(f"{s} soru üzerinde:")
    print(f"  uydurmasız cevap: sayı ve konu karta uygun, dil doğru (ilk denemede): %{100 * sonuc['ilk_denemede_dogrulandi'] / s:.1f}")
    print(f"  uydurmasız cevap (yeniden denemeyle): %{100 * sonuc['dogrulandi'] / s:.1f}")
    print(f"  doğru sayıların hepsini veren cevap: %{100 * sonuc['sayilar_tam'] / s:.1f}")
    print(f"  şablon cevapla birebir aynı: %{100 * sonuc['birebir'] / s:.1f}")
    print("İlk denemede geçmeyenlerin nedenleri:", dict(neden_say.most_common()))
    print("En çok düşen konular (düşen / toplam):")
    for konu, h in konu_hata.most_common(25):
        print(f"  {konu}: {h} / {konu_say[konu]}")
    if fh:
        fh.close()
    return sonuc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--sp", required=True)
    ap.add_argument("--olc", help="sohbet test.jsonl: doğruluk ölçümü")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--hatalar", help="ölçümde ilk denemede geçmeyen cevaplar buraya (jsonl)")
    ap.add_argument("--kart")
    ap.add_argument("--soru")
    a = ap.parse_args()
    dr = Draugr(a.model, a.sp)
    if a.olc:
        olc(dr, a.olc, a.n, hatalar=a.hatalar)
    elif a.kart:
        if a.soru:
            print(dr.cevapla(a.kart, a.soru)[0])
            return
        gecmis = []
        while True:
            try:
                q = input("> ").strip()
            except EOFError:
                break
            if not q:
                break
            c, _, _ = dr.cevapla(a.kart, q, gecmis)
            print(c)
            gecmis.append((q, c))


if __name__ == "__main__":
    main()
