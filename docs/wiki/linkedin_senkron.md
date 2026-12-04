# LinkedIn Kaydedilenler Senkronu

LinkedIn'de kaydedilen gönderileri, LinkedIn API'si olmadan, uygulama içi gömülü tarayıcıyla kütüphaneye çeker. Tasarım: `docs/superpowers/specs/2026-12-04-linkedin-kaydedilenler-senkron-design.md`.

## Akış

1. **Bağlan** (Ayarlar → LinkedIn): `qml/linkedin/LinkedInWindow.qml` login modunda açılır, kullanıcı LinkedIn'in kendi giriş sayfasında giriş yapar. Adres `/feed` olunca `LinkedInBridge.markConnected()`.
2. **Senkronla** (Ayarlar ya da kütüphane araç çubuğundaki LinkedIn düğmesi; yalnızca bağlıyken): pencere `my-items/saved-posts` sayfasını açar. Zamanlayıcı 1,5–4 sn rastgele aralıkla `qml/linkedin/saved_posts.js`'yi çalıştırır: metni tam açık gönderileri döndürür, "…daha fazla"ya tıklar, sonra kaydırır.
3. Gelen parti `LinkedInBridge.submitBatch` → `LinkedInResolveWorker` (`lnkd.in` çözümü, arka plan) → `LinkedInController.import_post` → `LinkedInImportService` (ana thread).
4. **Durma:** tek senkronda 300 gönderi; ya da geçmiş taraması bittiyse (`user_settings["linkedin.full_scan_done"]`) bilinen bir URN'ye ulaşınca; ya da art arda 3 turda yeni gönderi gelmezse (liste sonu → geçmiş taraması bitti sayılır).
5. **Oturum düşerse** (`/login`, `/uas/login`, `/authwall`) senkron durur, bağlantı kopuk işaretlenir. `/checkpoint` doğrulamasını kullanıcı pencerede geçer. Yönlendirme kuralları: `ui_qml/bridges/linkedin_bridge.py::url_action`.

## Gönderi → kaynak

- Adres: gönderideki ilk LinkedIn dışı bağlantı (`utils/linkedin_utils.py::external_links`), yoksa `https://www.linkedin.com/feed/update/urn:li:activity:<id>/`.
- Başlık: önizleme başlığı → metnin ilk satırı (≤120) → `LinkedIn gönderisi — <yazar>` → `LinkedIn gönderisi`.
- `content` = gönderi metni (repost notu başa eklenir); durum `INBOX`; etiket `linkedin`.
- `extra_metadata["linkedin"] = {urn, post_url, author, author_url, other_links, imported_at}`. Bilinen URN'ler: `ResourceRepository.linkedin_urns()` (SQLite `json_extract`).
- Adres zaten varsa (`ResourceService.find_by_url`, `normalize_url` kuralı) yeni kaynak açılmaz; mevcut kayda yalnızca `linkedin` metadata'sı ve etiketi eklenir.
- Dış bağlantılı yeni kaynaklar için mevcut metadata çekimi (`MetadataScraper.schedule`) çalışır; gönderi-adresli kaynaklar için çalışmaz (giriş ister).
- Kapsam dışı: iş ilanları, LinkedIn "belge" (PDF) gönderilerindeki dosya.

## Oturum ve güvenlik

- Profil: `QQuickWebEngineProfile("linkedin")`, klasör `core/paths.py::linkedin_profile_dir()` = `%LOCALAPPDATA%\PKM\linkedin_profile` (Roaming değil).
- Uygulama kodu çerez okumaz/yazmaz/loglamaz; loglarda yalnızca sayılar ve URN'ler.
- **Oturumu Kapat:** profil bu süreçte açıldıysa `cookieStore().deleteAllCookies()` + `clearHttpCache()`, açılmadıysa klasör silinir; `full_scan_done` sıfırlanır.
- `QtWebEngineQuick.initialize()` `main.py`'de `QGuiApplication`'dan önce çağrılır.
- **Doğrulanacak:** çerezlerin diskte şifreli tutulup tutulmadığı (profil `Cookies` SQLite: `li_at` satırında `value` boş, `encrypted_value` `v10`/`v11` önekli mi). Henüz kontrol edilmedi.

## Bakım

- LinkedIn arayüzü değişince yalnızca `qml/linkedin/saved_posts.js` başındaki `SELECTORS` güncellenir. Seçiciler canlı sayfada henüz doğrulanmadı.
- Seçici incelemesi: `QTWEBENGINE_REMOTE_DEBUGGING=9222` ile uygulamayı başlatıp `http://localhost:9222`.
- Testler: `tests/test_utils/test_linkedin_utils.py`, `tests/test_services/test_linkedin_import_service.py`, `tests/test_controllers/test_linkedin_controller.py`, `tests/test_qml/test_linkedin_bridge.py`, `tests/test_qml/test_linkedin_window.py` (WebEngine ayrı süreçte: `tests/test_qml/scripts/linkedin_window_probe.py`).

## Riskler

LinkedIn kullanım koşulları otomatik veri toplamayı yasaklar; senkron yalnızca kullanıcı tetiklediğinde ve düşük hızda çalışır, risk sıfır değildir.
