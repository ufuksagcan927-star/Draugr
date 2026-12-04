"""Draugr dil modeli: ortak ayarlar (özel işaretler, kaynak adları, model boyları)."""
KART, SORU, CEVAP, SON = "<|kart|>", "<|soru|>", "<|cevap|>", "<|son|>"
OZEL = [KART, SORU, CEVAP, SON]

# Ön eğitim kaynakları ve karışım ağırlıkları (bulunamayan kaynak atlanır, kalanlar yeniden ölçeklenir).
ON_EGITIM_KARISIM = {
    "web_tr": 0.42,          # FineWeb-2 Türkçe (ODC-By)
    "wiki_tr": 0.25,         # Türkçe Vikipedi, astronomi dışı (CC BY-SA)
    "wiki_tr_astro": 0.06,   # Türkçe Vikipedi, astronomi maddeleri
    "wiki_en_astro": 0.08,   # İngilizce Vikipedi, astronomi maddeleri
    "ek_en": 0.06,           # Antigravity'nin topladığı İngilizce astronomi (OpenStax, arXiv, NASA)
    "ek_tr": 0.03,           # Antigravity'nin topladığı Türkçe astronomi
    "sohbet": 0.10,          # yıldız kartı sohbetleri (ön eğitimde tüm metin öğrenilir)
}
# Sohbet aşaması: çoğunlukla kart sohbetleri (yalnızca cevaplardan öğrenir), dil unutulmasın diye biraz genel metin.
SOHBET_KARISIM = {"sohbet": 0.80, "web_tr": 0.08, "wiki_tr": 0.06, "wiki_tr_astro": 0.03, "wiki_en_astro": 0.03}

# Model boyları. Parametre sayısı 32k sözlükle (bağlı gömme) yaklaşık.
BOYLAR = {
    # Kaggle denemesi: hattın çalıştığını görmek için (≈ 23M)
    "mini":  dict(n_katman=6,  n_bas=6,  d_model=384, blok=512),
    # Colab A100, ilk gerçek model (≈ 42M)
    "kucuk": dict(n_katman=8,  n_bas=8,  d_model=512, blok=1024),
    # Colab A100, birimler yeterse (≈ 110M)
    "orta":  dict(n_katman=12, n_bas=12, d_model=768, blok=1024),
}
