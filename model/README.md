# Draugr v0.1 (kucuk, 42 milyon parametre)

Sıfırdan eğitilmiş ilk Draugr. 8 katman, d512, 32 bin parçalık sözlük, 1024 parça bağlam.

| Dosya | Ne |
|---|---|
| `model_sohbet.pt` | Model ağırlıkları (PyTorch, fp16 saklandı; yüklenince fp32'ye çevrilir) |
| `draugr_sp.model` | SentencePiece sözlüğü |

**Eğitim:** Colab L4'te yapıldı. Ön eğitimde 1,5 milyar parça işlendi: Türkçe web ve Vikipedi, Türkçe ve İngilizce astronomi metni. Ardından 150 milyon parçalık kart sohbeti eğitimi yapıldı.

**Ölçüm** (594 test sorusu): uydurma sayı içermeyen cevap %100, doğru sayıların hepsini veren cevap %93,6.
fp16 kopya, özgün fp32 modelle aynı cevapları veriyor (15 test sorusunda 15'i aynı).

## Kullanım

```
pip install torch sentencepiece
python lm/sohbet.py --model model/model_sohbet.pt --sp model/draugr_sp.model \
    --kart '{"name":"Betelgeuse","con":"Ori","v":0.45,"plx":7.63,"eplx":1.64,"sp":"M2Ib","derived":{"dist_pc":131.1,"dist_ly":427.5,"teff":3794,"cls":"M","lum_class":"Ib"}}' \
    --soru "Bu yıldızı anlat."
```

Python'dan:

```python
import sys; sys.path.insert(0, "lm")
from sohbet import Draugr
dr = Draugr("model/model_sohbet.pt", "model/draugr_sp.model")
cevap, dogrulandi, deneme = dr.cevapla(kart_json, "Ne kadar uzak?")
```

Her cevap `data/verify.py` ve `lm/denetim.py` denetiminden geçer. Kartta olmayan bir sayı ya da konu içeren cevap gösterilmez.
Kart, eğitimdeki kartlarla aynı biçimde olmalı (`lm/sohbet_verisi.py` içindeki `kart_girdisi`).

## Tarayıcıda (LichSpec sitesi)

```
pip install torch onnx onnxruntime sentencepiece
python lm/onnx_aktar.py --model model/model_sohbet.pt --cikti out/onnx/draugr.onnx --sozluk model/draugr_sp.model
```

İki dosya yazılır: `draugr.onnx` (43 MB) ve `draugr_sozluk.json` (410 KB). ONNX modeli önbellekli (KV cache) ve
ağırlıkları int8: bloklardaki matris çarpımları dinamik nicelemeyle, gömme tablosu satır başına ölçekle. Bağlı
gömme dosyada bir kez saklanır. 30 test sorusunda int8 model PyTorch modeliyle 27 cevapta birebir aynı; denetimden
geçen cevap sayısı ikisinde de aynı (29). Site bu iki dosyayı LichSpec'in `web/models/` klasöründen yükler;
sözlük, sayı denetimi (`verify.py`) ve konu süzgeci (`denetim.py`) orada JavaScript'e çevrildi (`web/js/draugr_lm.js`)
ve Python'la aynı sonucu verdiği 8 bin metin ve 9,6 bin cevapta denendi.
