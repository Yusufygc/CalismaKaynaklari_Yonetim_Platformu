# Telegram Bot Gelen Kutusu ve Windows Başlangıç Senkronizasyonu

Telefondan Telegram botuna gönderilen linkleri, kısa notları, Türkçe `#etiket`'leri, akademik kimlikleri (DOI/arXiv/ISBN/PMID) ve PDF dosyalarını (≤20 MB) doğrudan uygulamanın **Gelen Kutusu (`INBOX`)** akışına aktarır.

## Mimari

- **Host'suz başlangıç:** Varsayılan adaptör (`services/telegram_source.py::TelegramBotApiSource`) doğrudan Telegram Bot API (`getUpdates`, `getFile`, `sendMessage`, `getMe`) ile konuşur. Ek bağımlılık gerektirmez (`requests` zaten mevcut).
- **İleride cPanel PHP relay:** Kuyruk erişimi `TelegramQueueSource` (`typing.Protocol`) arkasındadır. İleride 24 saatten uzun PC kapalı kalma ihtiyacı doğarsa, aynı protokolü uygulayan ikinci bir adaptör eklenebilir.
- **İki aşamalı senkronizasyon (`services/telegram_sync_service.py` + `services/telegram_enrichment.py`):**
  1. `fetch_telegram_batch`: ağ istekleri, metadata/kimlik çözümleme ve PDF indirme/hazırlık (arka plan thread'inde, DB'ye dokunmaz).
  2. `apply_telegram_batch`: SQLite yazımı (`ResourceService`, `DocumentService`), URL/SHA-256 tekilleştirme ve `user_settings.json` güncellemesi.
  3. `finalize_telegram_batch`: DB yazımından sonra Telegram `offset` onayı ve kullanıcıya kısa onay yanıtı.
- **Kart açıklaması, akıllı başlık ve Yanıtla (Reply):**
  - Kullanıcı notu hem `content` hem de kartta görünen `extra_metadata["description"]` alanına yazılır (tek satırlık not zaten başlık olduysa kartta ikinci kez tekrarlanmaz; çok satırlıysa kalan satırlar gösterilir).
  - Instagram/X/LinkedIn/TikTok gibi giriş duvarı yüzünden boş veya jenerik (`"Instagram"`, `"Log in"`, ham URL) başlık dönen linklerde, açıklama varsa ilk satır başlık yapılır.
  - Önceden paylaşılan bir link mesajına **Yanıtla (Reply)** ile açıklama/`#etiket` yazıldığında, aynı URL açıklamayla tekrar yollandığında, mobilde Paylaş > Telegram'dan arka arkaya (`<= 5 sn`) düşen çıplak URL + not çifti geldiğinde (`coalesce_share_sheet_messages` + çapraz-batch eşleştirme) veya mesaj Telegram'da **Düzenlendiğinde** (`edited_message`), yeni kayıt açılmaz; mevcut kaynağın açıklaması, etiketleri ve jenerikse başlığı güncellenir.

## Yapılandırma ve Güvenlik

- Ayarlar SQLite dışında `%APPDATA%/PKM/user_settings.json` içinde tutulur (`core/constants/telegram.py`); veritabanı yedeklerinde token sızmaz.
- Bot token'ı arayüzde yazma-yalnızdır: QML `state` içine ham token dönmez; yalnızca `hasBotToken` ve maskeli `tokenHint` (`123****ABCD`) sunulur (`Değiştir` / `Kaldır`).
- Bot token'ı log/hata mesajlarında `mask_bot_token` ile `***` olarak maskelenir.
- Yalnızca kayıtlı `chat_id` kabul edilir; yetkisiz mesajlar uyarı loguyla atlanır ve `last_update_id` ilerletilir.
- Testlerde ağa çıkmamak için `PKM_NO_TELEGRAM_SYNC=1` desteklenir.

## Modüller

| Katman | Dosya |
|--------|-------|
| Sabitler & ayarlar | `core/constants/telegram.py` |
| Ayrıştırıcı (saf) | `services/telegram_parser.py` |
| Port & Bot API adaptörü | `services/telegram_source.py` |
| Senkron servisi | `services/telegram_sync_service.py` |
| Windows Task Scheduler | `services/windows_startup_service.py` |
| Worker'lar | `workers/telegram_worker.py` |
| UI Alt-Köprüsü | `ui_qml/bridges/telegram_bridge.py` (`bridge.settings.telegram`) |
| QML Ayarlar Paneli | `qml/components/TelegramSettingsPanel.qml` |

## Windows Başlangıç ve Tek-Örnek

- `main.py --telegram-sync`: QtWebEngine/GUI yüklemeden `QCoreApplication` ile çalışır.
- Çalışan GUI örneği varsa `SingleInstance` IPC (`SYNC_TELEGRAM_MESSAGE = "sync_telegram"`) ile senkronu ona devreder; yoksa `%APPDATA%/PKM/telegram_sync.lock` dosyasını kilitleyerek eşzamanlı SQLite erişimini önler.
- `WindowsStartupService` kullanıcı düzeyinde (`LeastPrivilege`, UAC istemeden) `KaynakYonetimPlatformu_TelegramSync` görevini kurar (oturum açılışından 30 sn sonra ve 30 dk'da bir, pilde çalışır).

## İlgili sayfalar

[[core_servisler]] · [[ayiklama]] · [[pdfkit]] · [[qml_arayuz]] · [[index]] · [[log]]
