# Mimari ve Kodlama Kuralları

**Kaynak:** [[rules]] (`docs/wiki/rules.md`)

## Yazılım Prensipleri
- **SOLID:** Tek sorumluluk, genişlemeye açık/değişime kapalı. Dependency Inversion için `typing.Protocol` **yalnızca sınırda** (ikinci uygulama ya da test sahtesi gereken yer): `pdfkit/app/ports.py`, `services/ports.py::ResourceStore` (`TriageService`, `LinkedInImportService` isteğe bağlı `repo=` alır). Her repository için ABC yazılmaz.
- **Metrik ratchet:** `scripts/code_metrics.py` (eşikler: dosya 500, sınıf 300 satır / 20 metot, fonksiyon 50 satır, 5 parametre (keyword-only dahil; `*` eklemek aşımı gizlemez), CC 10) + `tests/test_architecture/`: yeni ya da büyüyen aşım ve `ui_qml/`'de yeni çalışma anı `models`/`sqlalchemy` importu testi kırar; küçülen aşım kabul listesinin güncellenmesini ister. Yalnız tip için importlar `TYPE_CHECKING` altına, açıklama tırnaklı (`"Resource"`).
- **Clean Code:** İsimler self-documenting (`extract_metadata_from_url()` > `process_data()`). Yorumlar sadece "Neden?" için.
- **DRY:** Ortak mantık `utils/` veya `helpers/` altına taşınır.
- **Teknik Borç Yasağı:** "Şimdilik çalışsın" (hack) yaklaşımı yasaktır.

## Merkezi Varlık Yönetimi
| Kaynak | Dosya |
|--------|-------|
| Stringler | `core/constants/strings.py` (`AppStrings`) |
| Tasarım Token'ları | `qml/theme/Theme.qml` (renkler, fontlar, radius, gölgeler) |
| İkonlar | `ui_qml/image_provider.py` (`image://icon/`) + `assets/icons/` (SVG) |

## Stil Yönetimi (QML Declarative Theme)
- Bileşen içi inline hardcoded renk kullanımı YASAKTIR.
- Tüm stil ve görsel token'lar `qml/theme/Theme.qml` singleton'ı üzerinden yönetilir.
- Notion / Linear minimalist tasarım dili; reaktif `isDark` temalandırması kullanılır.

## Mimari Desenler
- **MVC/MVP:** UI veritabanını doğrudan çağıramaz; her zaman Controller/Service üzerinden.
- **Repository Pattern:** DB sorguları `repositories/` içinde izole edilir. `commit()` ve `rollback()` sadece `services/` katmanındadır.
- **Dependency Injection:** Bağımlılıklar `__init__` üzerinden dışarıdan alınır; bileşenler mock'lanabilir olmalıdır.
- **Event-Driven UI:** UI güncellemeleri için PySide6 `Signal/Slot` ve `event_bus` kullanılır → bkz. [[event_bus]].

## Katman Hiyerarşisi
- `qml/` (Views, Components, Theme) -> `ui_qml/` (kök Bridge + alt-bridge'ler, List Models) -> `controllers/` (alan bazlı controller'lar) -> `services/` (Business Logic & Transactions) -> `repositories/` (SQLAlchemy Queries) -> `models/` (Declarative Entities)
- `workers/`: Arka plan iş parçacıkları (`scrape_worker.py`, `extract_worker.py`) `QThreadPool` ile yönetilir. Sinyaller `workers/emit.py::emit_safely(signals, "ad", ...)` ile yayılır: kapanışta sinyal nesnesi silinmişse sonuç sessizce atılır. Worker sinyali bir QObject'in **bağlı metoduna** bağlanır; lambda worker thread'inde koşar.
- `core/`: En alt altyapı katmanıdır (logger, paths, config, exceptions, net_utils, events). Üst katmanlara bağımlılığı kesinlikle yoktur.

## Controller Mimarisi
- **Hata kalıbı tek dekoratörde** (2026-12-05): `controllers/_guard.py::guarded(mesaj, default, *, notify=True)` — istisnayı `log.exception` ile yazar, `event_bus.error_occurred` yayar (`notify=False` ise yaymaz), `default` döndürür (çağrılabilir `default` fabrikadır: `dict`, `list`). Başarı sinyalleri gövdede kalır. `LinkedInController` kendi akışıyla kaldı.
- **Controller'lar doğrudan enjekte edilir** (2026-09-30): eski `MainController` facade'i kaldırıldı (37 metotluk salt delege sınıf; her özellik 4-5 dosyada delege gerektiriyordu). `ui_qml/context.py::Controllers` altı controller'ı (`resources, categories, tags, highlights, vocabulary, saved_searches`; `pdf_notes` Faz 8'de kalktı) tek `session`'dan kurar; alt-bridge'ler yalnızca ihtiyaç duyduklarını `BridgeContext.controllers` üzerinden kullanır.

## Konfigürasyon, Hata, Log
- **Config:** `core/config.py` (Pydantic BaseSettings veya `os.environ`)
- **Exceptions:** `core/exceptions.py` özel sınıflar → bkz. [[core_servisler]]
- **Logger:** `core/logger.py` — konsol + dosya (`app.log`, UTF-8), `print()` yasaktır. Konsol akışı UTF-8 + `errors="replace"`e alınır (Windows'ta yönlendirilen çıktı cp1254 olunca Türkçe satırlar kayboluyordu).

## Yol Çözümleme (Exe Uyumlu)
- **Tek nokta:** `core/paths.py`. Doğrudan `__file__` + relative traversal **yasak**.
- `resource_path(*parts)` → salt-okunur paket içi kaynaklar (QSS, ikon). Frozen exe'de `sys._MEIPASS`, dev'de proje kökü (2026-09-28: `pkm_app/` klasörü kaldırıldı, kod doğrudan kökte).
- `user_data_dir()` → yazılabilir kullanıcı verisi (SQLite, `app.log`). Windows `%APPDATA%/PKM`, macOS `~/Library/Application Support/PKM`, Linux `$XDG_DATA_HOME/PKM`.
- PyInstaller build örneği: `pyinstaller --onefile --windowed --add-data "assets;assets" main.py`.

## İlgili Sayfalar
[[dizin_yapisi]] · [[core_servisler]] · [[event_bus]] · [[qml_arayuz]]
