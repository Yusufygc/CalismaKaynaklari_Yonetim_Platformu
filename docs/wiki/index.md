# Wiki İçerik Haritası — PKM / Kaynak Yönetim Platformu

**Stack:** PySide6 QML · SQLAlchemy 2.0 · SQLite · Alembic  
**Ortam:** proje kökündeki `.venv` (Python 3.10)

---

## Kurallar ve Mimari

| Sayfa | Özet |
|-------|------|
| [[rules]] | Projenin anayasası: yazılım prensipleri, katman/DI kuralları, wiki ve commit disiplini, izinli log işlem tipleri |
| [[cozulen_hatalar]] | Çözülen hataların kök sebepleri, düzeltmeleri, regresyon testleri ve tekrarlanmaması gereken teknik dersler |
| [[mimari_kurallari]] | SOLID, Clean Code, DRY, merkezi varlık yönetimi, katman kuralları |
| [[dizin_yapisi]] | Proje kök dizini, her modülün sorumluluğu, katman tablosu |

## Veritabanı

| Sayfa | Özet |
|-------|------|
| [[veritabani_semasi]] | Tüm tablolar (categories, tags, resources, highlights, vocabulary ve pdfkit tabloları: belgeler, alıntı/not/kelime, okuma durumu, tam metin dizini), alan tanımları |
| [[veritabani_migrasyonlari]] | Alembic'e geçiş: env.py yapılandırması, init_db() fresh/legacy/managed akışı, yeni migration ekleme |

## Servisler ve İş Mantığı

| Sayfa | Özet |
|-------|------|
| [[core_servisler]] | Repository/Service/Controller katmanları, ResourceService.update_resource, TagService CRUD, URL regex, custom exceptions |
| [[ayiklama]] | Gelen Kutusu ayıklama (tut/sil, geri alma, toplu silme) ve tazelik rozeti |

## PDF Modülü

| Sayfa | Özet |
|-------|------|
| [[pdfkit]] | Bağımsız PDF paketi: içerik adresli belge deposu, alıntı çapası ve artımlı modeller, okuma durumu, PDF içi tam metin araması (FTS5), künye doldurma, literatür matrisi, PDF.js okuyucu |

## Arayüz (UI/UX)

| Sayfa | Özet |
|-------|------|
| [[qml_arayuz]] | QML/QtQuick mimarisi: Notion/Linear tasarım dili, Slide-over Inspector, QmlBridge, ResourceListModel |

## Altyapı ve Dağıtım

| Sayfa | Özet |
|-------|------|
| [[event_bus]] | Singleton+Observer event sistemi, sinyaller, emit/connect kuralları |
| [[telegram_bot]] | Telegram bot gelen kutusu, `TelegramQueueSource` portu, `--telegram-sync` headless CLI ve Windows başlangıç görevi |
| [[exe_dagitim_ve_guncelleme]] | Kararlı exe (deterministic launcher), Smart App Control koruması, Inno Setup, GitHub Actions yayını ve uygulama içi güncelleme |

## Meta

| Sayfa | Özet |
|-------|------|
| [[log]] | Kronolojik değişiklik kayıt defteri |

---

## Operasyon Komutları (Anayasa)

| Komut | Ne yapar |
|-------|----------|
| `[INGEST]` | Yeni kaynak al → wiki sayfası oluştur → `index.md` + `log.md` güncelle |
| `[QUERY]` | `index.md` → ilgili sayfa → wiki bilgisiyle cevap ver |
| `[LINT]` | Çelişki, orphan sayfa, kırık link tara → rapor sun → onay sonrası düzelt |

**Kural:** Her sohbet başında `docs/wiki/index.md` okunur. Sıfırdan keşif yapılmaz; biriken bilgi kullanılır.
