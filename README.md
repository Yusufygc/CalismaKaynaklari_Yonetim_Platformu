# Kaynak Yönetim Platformu (PKM)

Çalışma kaynaklarını (makale, PDF, video, web bağlantısı, LinkedIn kaydedilenleri) tek yerde toplayan,
okuyan ve not alan Windows masaüstü uygulaması. Arayüz QML (PySide6), veri yerel SQLite'ta tutulur.

## Özellikler

- **Kütüphane:** kaynak ekleme, kategori/etiket/durum süzgeçleri, sabitleme, favoriler, tazelik rozeti.
- **Okuyucu:** web makalesi tam metni ve yerleşik PDF okuyucu; alıntı, sayfa notu ve kelime havuzu.
- **Bilgi Havuzu:** alıntılar, literatür matrisi, PDF içi tam metin arama.
- **Makale Market:** OpenAlex üzerinden makale arama, açık erişim PDF bulma, kayıtlı aramalar.
- **LinkedIn senkronu:** kaydedilen gönderiler gömülü tarayıcıyla (oturumu kullanıcı açar) içe alınır.
- **Ayıklama:** Gelen Kutusu'nu site gruplarına göre Tut/Sil kararlarıyla hızla temizleme.
- **Obsidian:** kaynak notlarını bir vault klasörüne eşitleme.
- **Güncelleme:** GitHub Releases'tan SHA-256 doğrulamalı kurulum indirme.

## Kurulum

Python 3.10 gerekir.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.lock
```

İsteğe bağlı ayarlar için `.env.example` dosyasını `.env` olarak kopyalayın.

## Çalıştırma

```powershell
.venv\Scripts\python.exe main.py
```

## Test

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest tests/
```

## Mimari

QML arayüzü → köprüler (`ui_qml/`) → controller'lar → servisler (iş kuralı, commit/rollback) →
repository'ler (yalnızca sorgu) → SQLAlchemy modelleri. Ayrıntılar ve tasarım kararları
[`docs/wiki/index.md`](docs/wiki/index.md) içinde.
