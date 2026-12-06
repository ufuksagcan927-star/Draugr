"""Draugr'ın sözlüğünü (SentencePiece BPE, 32 bin parça) derlemden eğitir.

Rakamlar tek tek parçalanır (sayıları harf harf kopyalamak, uydurmayı azaltır); bilinmeyen karakterler
bayta düşer; sohbet işaretleri (<|kart|> …) tek parçadır.

    python lm/tokenizer.py --ham /content/ham --sohbet out/sohbet --cikti /content/veri/draugr_sp
"""
import argparse
import gzip
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import OZEL  # noqa: E402

# Örneklemde kaynak başına üst sınır (karakter). Türkçe ağırlıklı, astronomi ve kartlar iyi temsil edilsin.
PAY = {"web_tr": 350e6, "wiki_tr": 250e6, "wiki_tr_astro": 60e6, "wiki_en_astro": 120e6,
       "ek_en": 60e6, "ek_tr": 40e6, "web_en_astro": 80e6, "web_tr_astro": 60e6, "sohbet": 60e6}


def satirlar(yol, sinir, rng, oran=1.0):
    op = gzip.open if yol.endswith(".gz") else open
    n = 0
    with op(yol, "rt", encoding="utf-8") as fh:
        for line in fh:
            if rng.random() > oran:
                continue
            r = json.loads(line)
            t = r.get("text") or r.get("metin") or ""
            for s in t.split("\n"):
                s = s.strip()
                if s:
                    yield s[:4000]
                    n += len(s)
            if n >= sinir:
                return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ham", required=True)
    ap.add_argument("--sohbet", required=True, help="sohbet_verisi.py çıktısı (train.jsonl)")
    ap.add_argument("--cikti", required=True, help="model dosyası öneki (…/draugr_sp)")
    ap.add_argument("--sozluk", type=int, default=32000)
    ap.add_argument("--cumle", type=int, default=4_000_000, help="eğitimde kullanılacak en çok satır")
    a = ap.parse_args()
    import sentencepiece as spm
    rng = random.Random(0)
    os.makedirs(os.path.dirname(os.path.abspath(a.cikti)), exist_ok=True)
    ornek = a.cikti + "_ornek.txt"
    with open(ornek, "w", encoding="utf-8") as fo:
        for ad, sinir in PAY.items():
            yol = os.path.join(a.sohbet, "train.jsonl") if ad == "sohbet" else os.path.join(a.ham, ad + ".jsonl.gz")
            if not os.path.exists(yol):
                continue
            boy = os.path.getsize(yol) * (3.0 if yol.endswith(".gz") else 1.0)
            oran = min(1.0, 1.5 * sinir / max(boy, 1))
            n = 0
            for s in satirlar(yol, sinir, rng, oran):
                fo.write(s + "\n")
                n += len(s)
            print(f"  {ad}: {n / 1e6:.0f} M karakter", flush=True)
    spm.SentencePieceTrainer.train(
        input=ornek, model_prefix=a.cikti, model_type="bpe", vocab_size=a.sozluk,
        character_coverage=0.9999, byte_fallback=True, split_digits=True,
        normalization_rule_name="identity", remove_extra_whitespaces=False, add_dummy_prefix=False, allow_whitespace_only_pieces=True,
        user_defined_symbols=OZEL + ["\n"], unk_id=0, bos_id=1, eos_id=2, pad_id=3,
        input_sentence_size=a.cumle, shuffle_input_sentence=True, max_sentence_length=8192,
        num_threads=os.cpu_count(), train_extremely_large_corpus=False)
    os.remove(ornek)
    sp = spm.SentencePieceProcessor(model_file=a.cikti + ".model")
    deneme = "<|kart|>{\"teff\":4318}\n<|soru|>Ne kadar sıcak?\n<|cevap|>Yüzey sıcaklığı 4.318 K.<|son|>"
    print("sözlük:", sp.get_piece_size(), "| örnek:", sp.encode(deneme, out_type=str)[:24])
    assert sp.decode(sp.encode(deneme)) == deneme, "tokenizer metni geri kuramadı"


if __name__ == "__main__":
    main()
