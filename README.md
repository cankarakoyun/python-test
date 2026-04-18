# Restaurant Competitor Checker

Excel yükle → her restoran için 4 Türk yemek platformunda (Trendyol Go, Getir Yemek,
Migros Yemek, Yemeksepeti) hazır arama linkleri al → tarayıcıda hızlıca kontrol et
→ sonucu checkbox'larla işaretle → güncellenmiş Excel'i indir.

## Neden yarı-manuel?

Tam otomatik scraping 2026 itibariyle bu 4 platform için pratik değil:

- **Yemeksepeti**: PerimeterX bot koruması sunucu tarafı istekleri engelliyor.
- **Migros Yemek**: Sayfalar tamamen client-side render — sunucu boş HTML döner.
- **Trendyol Go**: Public web search endpoint'i yok (mobil app içinden çalışır).
- **Getir Yemek**: API session/auth zorunlu.

Residential proxy + headless browser ile aşılabilir ama **0 TL bütçeye sığmaz**.

## Lokal çalıştırma

```bash
python3.11 -m venv .venv   # veya 3.10+
source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Tarayıcıda `http://localhost:8501` açılır.

## Streamlit Community Cloud'a deploy (ücretsiz)

1. Bu dosyaları **public** bir GitHub reposuna push'la.
   - `streamlit_app.py`, `checker.py`, `requirements.txt`, `README.md`, `.gitignore`
   - Test Excel'lerini **commit etme** (`.gitignore` zaten filtreliyor).
2. [share.streamlit.io](https://share.streamlit.io) → giriş yap (GitHub'la) → **New app**.
3. Repo ve branch'i seç, main file: `streamlit_app.py`.
4. **Deploy**. ~2 dakika sonra `https://<app-adı>.streamlit.app` URL'in hazır.

## Excel formatı

Girdi Excel'inde en az **`Company / Account`** kolonu bulunmalı. Opsiyonel ama önerilen:
- `Street` → adresten şehir/ilçe bilgisi çekip arama sorgusuna ekler
- `Phone` → çıktıya aynen geçer

## Çıktı

İndirilen Excel'de orijinal kolonlar + şunlar eklenir:
- `On_TrendyolGo`, `On_Getir`, `On_MigrosYemek`, `On_Yemeksepeti` (bool)
- `Different_Branch_on_YS` (bool) — marka Yemeksepeti'nde var ama farklı şubeden
- `Notes` (serbest metin)

## Sınırlamalar

- **Oturum kaydı yok**: Tarayıcıyı kapatırsan işaretlediklerin gider. Uzun listelerde düzenli indir.
- **Streamlit Cloud free tier**: Public repo zorunlu, 1 GB RAM, inaktivite sonrası uyku.
