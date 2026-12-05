# Gelen Kutusu Ayıklama ve Tazelik

Gelen Kutusu'ndaki (`INBOX`) yığını tek tuşla "tut / sil" kararıyla eritir; kayıtların yaşını rozetle gösterir. Tasarım: `docs/superpowers/specs/2026-12-04-gelen-kutusu-ayiklama-design.md`.

## Akış

1. Kütüphane üst çubuğunda `Ayıkla (N)` (Gelen Kutusu boş değilken) → `bridge.triage.start()` + `setCurrentView("triage")` → `qml/views/TriageView.qml`.
2. Kuyruk `TriageService.inbox_queue()`: siteye göre gruplar (`group_key`: bağlantısız LinkedIn kaydı `LinkedIn gönderisi`, aksi hâlde `www.`'suz host, host yoksa `diğer`); gruplar büyükten küçüğe (eşitlikte ada göre), grup içinde en eski önce (`published_at`, sonra `id`). Kuyruk oturum başında bir kez kurulur.
3. Tuşlar: `K`/`→` tut, `D`/`←` sil, `Z` geri al, `O` bağlantıyı aç, `Esc` bitir. `TriageView`, main.qml'deki genel `Esc` kısayolunu `Keys.onShortcutOverride` ile önce alır.
4. **Tut** hemen yazılır (`PLANNED`). **Sil** bekleyen listeye girer; `finish()` sırasında `LibraryBridge.delete_quietly` ile topluca uygulanır (kütüphane bir kez yenilenir, tek bildirim: "X kaynak tutuldu, Y kaynak silindi."). Uygulama çökerse silme olmaz. Oturumda zaten silinmiş kayıt hata çıkarmadan atlanır.
5. Geri alma sınırsız, yalnızca oturum içinde; grup atlama (`skipGroup`) geri alınmaz, atlanan kayıtlar `INBOX` kalır.

- Ayıklama açıkken uygulama kapanırsa `aboutToQuit` → `finish()`: bekleyen silmeler uygulanır.
- Kart yüksekliği kalan alanla sınırlıdır (içerik kırpılır), karar düğmeleri küçük pencerede de görünür.

## Silinen LinkedIn gönderisi geri gelmez

Silinen LinkedIn kayıtlarının URN'leri `user_settings["linkedin.dismissed_urns"]` listesine eklenir (`DISMISSED_URNS_SETTING`, `ui_qml/bridges/linkedin_bridge.py`). Senkron "bilinen" kümesini `veritabanındaki URN'ler ∪ dismissed_urns` olarak kurar. Hesap bağlantısını kesmek bu listeyi silmez.

## Tazelik

- Yayın tarihi saklanmaz: LinkedIn aktivite kimliğinin üst 41 biti Unix milisaniyesidir (`utils/linkedin_utils.activity_published_at`). LinkedIn dışı kayıtlarda `created_at` (`services/triage_service.published_at`).
- `utils/freshness.freshness(published, now)` → `(etiket, bant)`: `< 1 gün` "bugün"; `< 30 gün` "N gün" (`fresh`); `< 365 gün` "N ay" (`normal`); aksi "N yıl" (`stale`).
- `qml/components/FreshnessBadge.qml`: `fresh` `Theme.statusCompleted`, `normal` `Theme.textSecondary`, `stale` `Theme.textMuted`. Ayıklama kartında ve kütüphane kartında (`ResourceListModel` rolleri `freshnessLabel` / `freshnessBand`).

## Katmanlar

`TriageView.qml` → `TriageBridge` (`ui_qml/bridges/triage_bridge.py`: kuyruk, konum, geri alma yığını, bekleyen silmeler) → `TriageController` → `TriageService` (commit `ResourceService`'te).

Kart sözlüğü servis katmanında kurulur (`services/triage_service.py::triage_card(resource, now)`, önizleme `PREVIEW_LINES` = 8 satır); `TriageController.inbox_cards(now)` sözlük listesi döndürür, köprü ORM modeline ve servislere uzanmaz. `keep(id)` / `return_to_inbox(id)` durum enum'unu controller'da tutar.
