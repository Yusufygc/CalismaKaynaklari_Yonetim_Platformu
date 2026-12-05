# Windows Exe, Dağıtım ve Uygulama İçi Güncelleme Sistemi

**İlgili:** [[rules]] · [[mimari_kurallari]] · [[dizin_yapisi]] · [[qml_arayuz]]

Bu sayfa, uygulamanın kod imzalamasız (unsigned) olarak Windows 11 Akıllı Uygulama Denetimi (Smart App Control - SAC) ve SmartScreen engellerine takılmadan paketlenmesi, GitHub Actions ile sürüm etiketi (`vX.Y.Z`) üzerinden yayınlanması ve uygulama içi sessiz güncelleme mimarisini açıklar.

---

## 1. Kararlı Exe İlkesi (Deterministic Launcher)

Windows SAC, imzasız her yeni çalıştırılabilir dosyanın SHA-256 özetini Microsoft bulut itibar sistemine sorar. Her sürümde exe içeriği değişirse, kullanıcılar rastgele "Uygulama Denetimi ilkesi bu dosyayı engelledi" (WinError 4551 / 1260) hatasıyla karşılaşır.

**Çözüm:**
1. **Sabit Başlatıcı (`packaging/launcher.py`):** Yalnızca 3 satırdır ve `from main import main; main()` çağırır. İçeriği asla değiştirilmez; exe özetini belirleyen sabit bir kabuktur.
2. **Kodlar Exe Dışında:** PyInstaller `--debug=noarchive` bayrağı ile modüller `.pyc` olarak `_internal/` klasöründe tutulur. Sürüm yükseltmelerinde exe değişmez, yalnızca `.pyc` dosyaları güncellenir.
3. **Zaman Damgası Sabitleme:** `SOURCE_DATE_EPOCH=1700000000` ortam değişkeni PE zaman damgasını dondurur.
4. **Sabit PE Sürümü (`packaging/launcher_version_info.txt`):** Gezgin dosya özellikleri sabit `1.0.0.0` olarak kalır. Gerçek ürün sürümü `core/version.py`, kurulum sihirbazı ve uygulama arayüzünde görünür.
5. **Onay Kapısı (`packaging/launcher.sha256`):** Yerelde ve CI'da derlenen launcher özeti bu dosya ile karşılaştırılır; özet beklenmedik şekilde değişirse derleme ve yayın derhal durur (`sys.exit(1)`).

---

## 2. Kurulum Sihirbazı (Inno Setup 6)

`packaging/P011_KaynakYonetim.iss`:
- **Sabit AppId:** `{{7470CA3F-5001-4DFC-BFF7-5535C9C85DAD}}` (güncellemelerin mevcut kurulumun üstüne yazması için değiştirilmez).
- **Kullanıcı Yetkisi (`PrivilegesRequired=lowest`):** Kurulum `%LOCALAPPDATA%\Programs\KaynakYonetimPlatformu` altına yapılır. UAC şifresi sormaz, standart kullanıcı yetkisiyle sessiz güncellenebilir.
- **Sessiz Yeniden Başlatma (`Check: RelaunchAfterUpdate`):** Uygulama içi güncelleme `/SILENT` ile çalıştığında kurulum bitiminde uygulamayı kendiliğinden açar; test amaçlı `/VERYSILENT` kurulumlarında açmaz.
- **Çalışan Uygulamayı Kapatma (`CloseApplications=yes`):** Güncelleme sırasında dosya kilidi hatası oluşmaması için Inno Setup çalışan eski uygulamayı kapatır.
- **Kod klasörü her kurulumda yenilenir (`[InstallDelete]` → `{app}\_internal`):** Inno yalnız yeni dosyaları yazar, sürümde adı değişen/kalkan dosyaları (eski `pythonXY.dll`, `*.pyd`, kalkan paketler) silmez. Yalnız kod klasörü silinir; kullanıcı verisi `%APPDATA%\PKM` / `%LOCALAPPDATA%\PKM`'dedir, `{app}` kökü asla silinmez (`test_inno_setup_renews_only_the_code_folder_on_upgrade`). **Yükseltme artık testi (2026-12-06, doğrulandı):** geçici klasöre `Setup-1.0.0.exe` kuruldu, `_internal`'a yapay artık (`eski_surum_kalintisi.cp310-win_amd64.pyd`, `kalkan_paket/`) ve `{app}` köküne işaret dosyası kondu, üstüne yayınlanmış `Setup-1.0.2.exe` (SHA-256 doğrulandı) `/VERYSILENT /CURRENTUSER /MERGETASKS=!desktopicon` ile kuruldu. Sonuç: iki artık da silindi, kök işaret dosyası durdu, exe ve `_internal` tam, kaldırıcı 0 döndü. İki sürüm de Python 3.10 olduğu için doğal artık (`python310.dll` → yeni DLL) bu denemede oluşmadı, yapay artıkla ölçüldü. Deneme sırasında kaldırma kaydı `RegistrationGuard` ile (o sırada yanlış anahtarı koruyordu, aşağıya bkz.), Başlat menüsü kısayolu dosya yedeğiyle korundu (deneme kurulumu kısayolun üstüne yazar, kaldırıcı siler); ikisi de eski hâline döndü.

---

## 3. Sürüm Yayınlama Süreci

1. **Tek Sürüm Kaynağı:** `core/version.py` (`__version__ = "X.Y.Z"`, `RELEASE_REPO = "Yusufygc/CalismaKaynaklari_Yonetim_Platformu"`).
2. **Sürüm Aracı (`tools/release.py`):**
   ```powershell
   python tools/release.py 1.0.1
   git push origin main
   git push origin v1.0.1
   ```
   Çalışma ağacının temiz olduğunu denetler, `core/version.py` sürümünü yükseltir, `chore(release): vX.Y.Z` commit'i atar ve ek açıklamalı git etiketi (`vX.Y.Z`) oluşturur.
3. **GitHub Actions (`.github/workflows/release.yml`):**
   - `v*` etiketi push edildiğinde tetiklenir (`windows-latest`).
   - `tools/release.py --check-tag` ile etiket ve sürüm uyumunu doğrular. Betik `python tools/release.py` ile çalıştığından `sys.path[0]` `tools/` olur; `core` içe aktarımı için kök dizini kendisi ekler (`tests/test_core/test_release_tool.py` betik olarak çalıştırıp dener).
   - Runner konsolu cp1252'dir; Türkçe çıktı ("Ğ", "ş") `UnicodeEncodeError` ile çöker. `release.py` stdout'u kendisi UTF-8'e çevirir (Tests iş akışı da betiği bu koşulla çalıştıran testi koşar), release iş akışı `build_installer.py` için ayrıca `PYTHONUTF8=1` ile koşar. İki hata da ilk etikete (`v1.0.1`, 2026-12-06) kadar hiç etiket push edilmediği için görünmemişti.
   - Proje commit kuralı Türkçe olduğundan sürüm commit'i elle atılabilir (`Sürüm X.Y.Z`); `tools/release.py` İngilizce `chore(release)` mesajı yazar.
   - Testleri (`pytest`) ve bağımlılık taramasını (`pip-audit`) koşar. Tarama 2026-12-05'ten beri **engelleyicidir** (`continue-on-error` kalktı). Yok sayılan tek kimlikler soupsieve CVE-2026-126190/126191/126193: düzeltmeleri Python ≥ 3.11.5 ister (proje 3.10) ve uygulama CSS seçici (`select`) kullanmaz. Python yükseltilince kaldırın.
   - `python build_installer.py` ile uygulamayı derler, onay kapısını (`launcher.sha256`) denetler, Inno Setup kurulum dosyasını ve `.sha256` özetini üretir.
   - `gh release create` ile GitHub Releases'e yükler.

---

## 4. Uygulama İçi Güncelleme Mimarisi

- **Servis (`services/update_service.py`):**
  - GitHub Releases API (`releases/latest`) üzerinden yeni sürüm denetimi. Ön sürümleri ve taslakları yok sayar, sayısal semver kıyaslaması yapar (`1.10.0 > 1.9.0`).
  - Sıkı güvenlik kontrolleri: İndirme URL'si yalnızca `https://github.com/{repo}/releases/download/...` kabul edilir. Kurulum dosya adı regex'e uymalıdır (`KaynakYonetimPlatformu-Setup-X.Y.Z.exe`). Maksimum boyut sınırı 400 MB'tır.
  - **Zorunlu SHA-256:** Asset `digest` veya `.sha256` dosyasından doğrulanır; özet yoksa veya uyuşmazsa dosya silinir ve güncelleme reddedilir.
  - `.sha256` asset adresi de indirme adresiyle aynı `_validated_download_url` denetiminden geçer.
  - `last_checked` yalnızca `releases/latest` başarıyla okunduktan sonra, **UTC** olarak yazılır; arayüz `format_local_datetime` ile yerel saatle gösterir. Log `core.logger.log` üzerinden `app.log`'a düşer.
  - **Bağımsız Süreç:** `/SILENT /SUPPRESSMSGBOXES /CLOSEAPPLICATIONS /LOG=...` ile başlatılır.
- **Windows SAC Otomatik Yeniden Deneme (Emniyet Ağı):**
  - Windows Akıllı Uygulama Denetimi kurulum dosyasını ilk anda engellerse (`WinError 4551 / 1260`), `UpdateBridge` 15 saniyede bir en çok 40 kez (10 dakika) kurulumu başlatmayı dener.
  - Engel kalkınca kurulum başlar ve uygulama kapanır.
  - Kullanıcı vazgeçerse veya süre dolarsa dosya Gezgin'de seçili gösterilir (`explorer.exe /select,...`).
- **Arayüz (`qml/dialogs/UpdateDialog.qml` & `qml/components/UpdateSettingsPanel.qml`):**
  - Minimalist tasarım dili (Theme token'ları).
  - İlerleme çubuğu, sürüm notları kutusu, "Şimdi Güncelle", "Bu Sürümü Atla", "Daha Sonra".
  - Ayarlar ekranında açılışta otomatik denetleme tercihi ve "Şimdi Denetle" butonu.
  - `UpdateBridge` worker sinyallerini bağlı metotlara bağlar (lambda değil) ve `ctx.thread_pool` kullanır: sonuç ana thread'de işlenir. `openReleasePage` yalnız http/https/mailto adresini açar.
  - Paketli exe'de (`is_frozen`) `APP_ENV` varsayılanı `production` → `LOG_LEVEL` INFO (bkz. `core/config.py`).
  - **Kalıntı temizliği (`cleanup_update_dir`):** `%TEMP%\KaynakYonetimPlatformuUpdate` içinde yalnız çalışan sürümden yeni (indirilmiş, kurulmamış) kurulum dosyası ve `install.log` kalır; eski/yarım/yabancı dosyalar silinir, boş klasör kaldırılır. Açılışta (`main.py`, denetim kapalı olsa da; UI fabrikasında değil ki testler gerçek `%TEMP%`'e dokunmasın) ve her `download_installer` başında çalışır. Kilitli dosya `debug` log'la atlanır.
  - Açılışta 3 saniye sonra arka planda sessiz denetim (`QTimer.singleShot(3000, bridge.update.startupCheck)`). `PKM_NO_UPDATE_CHECK=1` ortam değişkeniyle testlerde devre dışı bırakılabilir.

---

## 4b. Geliştirici makinesinde kalıntı

- `build_installer.py::prune_old_installers`: yeni kurulum dosyası üretilince `dist/installer`'daki eski `Setup-*.exe` ve `.sha256` silinir (yayınlanmış sürüm GitHub Release'te durur).
- `build_verify.launch_check`: `taskkill` sonrası `proc.wait(timeout=10)`; süreç ölmeden geçici kurulum klasörü silinirse açık log dosyası `rmtree(ignore_errors=True)`'yu sessizce bozar.
- Testler geçici dosyayı yalnız `tmp_path` ile açar; tam takım öncesi/sonrası `%TEMP%` listesi aynı kalmalı.
- **`build_verify.APP_ID` `.iss`'ten okunur (`read_app_id`):** Inno yalnız `{{`'yi kaçış sayar, `}` kalır; `AppId={{7470CA3F-…}}` kayıt defterinde `{7470CA3F-…}}_is1` olur (sonda iki `}`). Elle kopyalanmış tek `}`'li değer yüzünden `RegistrationGuard` var olmayan anahtarı koruyordu (`test_app_id_matches_the_real_inno_uninstall_key`). `.iss` AppId'si değiştirilmez: eski kurulumların üstüne yükseltme kopar.
- `tests/conftest.py` ilk importtan önce `LOG_FILE`'ı geçici `pkm_test_log_*` klasörüne yönlendirir (`core.logger` dosyayı import anında açar), `pytest_sessionfinish` önce `logging.shutdown()` sonra klasörü siler. Öncesinde testlerin bilerek ürettiği hatalar ("ag yok" vb.) gerçek `%APPDATA%\PKMpp.log`'a yazılıyordu (`test_tests_never_write_to_the_real_app_log`).
- **1.0.0 derlemesi kendini güncelleyemez:** denetim worker sinyalleri lambdaya bağlıydı (`e1e88d8` ile düzeldi), sonuç arayüze ulaşmaz, "Denetleniyor..." takılı kalır. 1.0.0 kurulu makineye v1.0.1+ bir kez elle kurulur.

---

## 4a. QtWebEngine (LinkedIn senkronu)

`main.py` `QtWebEngineQuick` import ettiği için PyInstaller paketine `QtWebEngineProcess.exe` ve Chromium kaynakları girer; kurulum ve güncelleme indirmesi büyür (fark henüz ölçülmedi). Yeni exe Smart App Control altında ayrıca denenmeli. Bkz. [[linkedin_senkron]].

## 5. Doğrulama Komutları

```powershell
# Sadece exe derleme ve onay kapısı denetimi
python build_exe.py

# Tek komutla exe + Inno Setup + yerel doğrulama + .sha256 üretimi
python build_installer.py

# Exe özetini bilerek güncellemek için (yalnızca yerelde test edildikten sonra)
python build_installer.py --update-launcher-hash
```
