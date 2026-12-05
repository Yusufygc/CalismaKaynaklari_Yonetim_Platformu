# LinkedIn Kaydedilenler Senkronu

LinkedIn'de kaydedilen gönderileri, LinkedIn API'si olmadan, uygulama içi gömülü tarayıcıyla kütüphaneye çeker. Tasarım: `docs/superpowers/specs/2026-12-04-linkedin-kaydedilenler-senkron-design.md`.

## Akış

1. **Bağlan** (Ayarlar → LinkedIn): `qml/linkedin/LinkedInWindow.qml` login modunda açılır, kullanıcı LinkedIn'in kendi giriş sayfasında giriş yapar. Adres `/feed` olunca `LinkedInBridge.markConnected()`.
   Sayfanın açtığı pencereler (örneğin "Google ile giriş") aynı profille ayrı pencerede açılır (`onNewWindowRequested` → `request.openIn`), sayfa kapatınca kapanır. Google gömülü tarayıcılarda girişi engelleyebilir; o durumda LinkedIn e-posta/şifresi kullanılır. Giriş sayfasındaki "Windows Güvenliği" penceresi LinkedIn'in geçiş anahtarı (passkey) önerisidir, iptal edilebilir.
2. **Senkronla** (Ayarlar ya da kütüphane araç çubuğundaki LinkedIn düğmesi; yalnızca bağlıyken): pencere `my-items/saved-posts` sayfasını açar. Zamanlayıcı 1,5–4 sn rastgele aralıkla `qml/linkedin/saved_posts.js`'yi çalıştırır: metni tam açık gönderileri döndürür, "…daha fazla"ya tıklar, sonra kaydırır.
3. Gelen parti `LinkedInBridge.submitBatch` → `LinkedInResolveWorker` (`lnkd.in` çözümü, arka plan) → `LinkedInController.import_post` → `LinkedInImportService` (ana thread).
4. **Durma:** `batchProcessed("stop"|"end"|"continue")`. `stop`: bu senkronda 300 yeni (henüz içe alınmamış) gönderi işlendi ya da geçmiş taraması bittiyse (`user_settings["linkedin.full_scan_done"]`) bilinen bir URN'ye ulaşıldı. Zaten içe alınmış gönderiler ne çözülür ne sınıra sayılır; ilk tarama sınıra takıldıysa sonraki senkron onların üzerinden geçip kaldığı yerden devam eder. `end` (liste sonu → geçmiş taraması bitti): sayfa dibindeyken ve "daha fazla sonuç" düğmesi yokken art arda 5 turda yeni gönderi gelmedi; hiç gönderi görülmemişse (yavaş yükleme, bozuk seçici) asla `end` sayılmaz.
   Pencere: aynı anda tek pencere (`qml/linkedin/launcher.js`), okuma sürerken ikinci okuma başlamaz (`pending`), doğrulama ekranında zamanlayıcı kurulmaz. Sayfa okuma sırasında yeniden yüklenirse `runJavaScript` yanıtı hiç dönmez: 15 sn'lik `readWatchdog` bekleyişi çözüp yeni tur kurar, geç gelen yanıt `readId` ile yok sayılır. Senkron yokken gelen parti de `stop` ile yanıtlanır. Çözüm işçisinin sonucu lambda'ya değil `_on_resolved` metoduna bağlanır: içe alma ana thread'de çalışmalı (SQLite oturumu).
   Bilinen küme ayıklamada silinen gönderileri de içerir (`linkedin.dismissed_urns`, bkz. [[ayiklama]]).
5. **Oturum düşerse** (`/login`, `/uas/login`, `/authwall`) senkron durur, bağlantı kopuk işaretlenir. `/checkpoint` doğrulamasını kullanıcı pencerede geçer. Yönlendirme kuralları: `ui_qml/bridges/linkedin_bridge.py::url_action`.

## Gönderi → kaynak

- Kaydedilenler listesi bağlantıları `<a>` olarak değil, gönderi metninde düz yazı olarak verir (`https://lnkd.in/...`). Bu yüzden bağlantılar sayfadaki `<a>`'lar + metindeki adreslerden (`utils/linkedin_utils.py::urls_in_text`) toplanır.
- Adres: gönderideki ilk geçerli LinkedIn dışı bağlantı (`utils/linkedin_utils.py::external_links` + `is_valid_web_url`), yoksa `https://www.linkedin.com/feed/update/urn:li:activity:<id>/`.
- Başlık: önizleme başlığı → metnin ilk satırı (≤120) → `LinkedIn gönderisi — <yazar>` → `LinkedIn gönderisi`.
- `content` = gönderi metni (repost notu başa eklenir); durum `INBOX`; etiket `linkedin`.
- `extra_metadata["linkedin"] = {urn, post_url, author, author_url, other_links, imported_at}`. Bilinen URN'ler: `ResourceRepository.linkedin_urns()` (SQLite `json_extract`).
- URN kontrolü tek satırlık sorgudur (`ResourceRepository.has_linkedin_urn`); `find_by_url` yalnızca `(id, url)` ikililerini tarar (`id_url_pairs`), eşleşeni id ile yükler (içerik/etiket yüklemesi yok).
- Adres zaten varsa (`ResourceService.find_by_url`, `normalize_url` kuralı) yeni kaynak açılmaz; mevcut kayda yalnızca `linkedin` metadata'sı ve etiketi eklenir.
- Dış bağlantılı yeni kaynaklar için mevcut metadata çekimi (`MetadataScraper.schedule`) çalışır; gönderi-adresli kaynaklar için çalışmaz (giriş ister).
- Kapsam dışı: iş ilanları, LinkedIn "belge" (PDF) gönderilerindeki dosya.

## Oturum ve güvenlik

- Profil: `QQuickWebEngineProfile("linkedin")`, klasör `core/paths.py::linkedin_profile_dir()` = `%LOCALAPPDATA%\PKM\linkedin_profile` (Roaming değil).
- Uygulama kodu çerez okumaz/yazmaz/loglamaz; loglarda yalnızca sayılar ve URN'ler (`add_new_resource` logu bu yüzden başlık yazmaz; SQL sorguları parametreleriyle yalnızca `SQL_LOG=true` iken loglanır).
- **Oturumu Kapat:** profil bu süreçte açıldıysa `cookieStore().deleteAllCookies()` + `clearHttpCache()`, açılmadıysa klasör silinir; `full_scan_done` sıfırlanır.
- `QtWebEngineQuick.initialize()` `main.py`'de `QGuiApplication`'dan önce çağrılır.
- **Doğrulanacak:** çerezlerin diskte şifreli tutulup tutulmadığı (profil `Cookies` SQLite: `li_at` satırında `value` boş, `encrypted_value` `v10`/`v11` önekli mi). Henüz kontrol edilmedi.

## Bakım

- LinkedIn arayüzü değişince yalnızca `qml/linkedin/saved_posts.js` başındaki `SELECTORS` güncellenir. Seçiciler 2026-12-04'te kaydedilmiş gerçek sayfaya göre düzeltildi; `tests/test_qml/fixtures/linkedin_saved_posts.html` o yapıyı (gerçek veri olmadan) taklit eder ve betik WebEngine içinde onun üzerinde sınanır. Yapı değişirse önce bu örneği güncelleyin.
- Senkron penceresi her turu konsola yalnızca sayılarla yazar (`LinkedIn tur: gonderi=… acilan=… dahaFazlaDugmesi=… sayfaSonu=…`).
- `lnkd.in` çözümü yönlendirme zincirinin LinkedIn dışına çıktığı ilk adımda durur; hedef sayfa hiç istenmez.
- Seçici incelemesi: `QTWEBENGINE_REMOTE_DEBUGGING=9222` ile uygulamayı başlatıp `http://localhost:9222`. **Yalnızca geliştirmede:** bu port açıkken oturum açık LinkedIn hesabına yerel her süreç erişebilir; işten sonra uygulamayı kapatın.
- Testler: `tests/test_utils/test_linkedin_utils.py`, `tests/test_services/test_linkedin_import_service.py`, `tests/test_controllers/test_linkedin_controller.py`, `tests/test_qml/test_linkedin_bridge.py`, `tests/test_qml/test_linkedin_window.py` (WebEngine ayrı süreçte: `tests/test_qml/scripts/linkedin_window_probe.py`).

## Riskler

LinkedIn kullanım koşulları otomatik veri toplamayı yasaklar; senkron yalnızca kullanıcı tetiklediğinde ve düşük hızda çalışır, risk sıfır değildir.
