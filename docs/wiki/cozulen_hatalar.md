# Çözülen Hatalar ve Alınan Dersler

Bu sayfa gerçekten yaşanıp çözülen hataların kök sebeplerini, düzeltmelerini, regresyon testlerini ve tekrarlanmaması gereken teknik kurallarını tek yerde toplar. [[rules]] kurallarını kısa ve okunabilir tutmak için yeni hata/ders kayıtları bu sayfaya eklenir.

---

## QML & Arayüz

### 1. Karttaki Pin ve Favori butonları yerine sağ çekmecenin açılması (2026-12-28)
- **Belirti:** `AppCard.qml` üzerindeki Pin veya Favori butonuna tıklayınca durum değişmiyor, doğrudan `InspectorDrawer` açılıyordu.
- **Kök sebep:** Tam kartı kaplayan `MouseArea` (`id: mouseArea`) `cardBody`'nin **son çocuğu** olduğu için görsel yığında Pin/Favori butonlarının üstünde kalıp tüm tıklamaları yutuyordu.
- **Çözüm:** `mouseArea` `cardBody`'nin **ilk çocuğu** yapıldı; hover görseli `isHovered` üzerinden hem `mouseArea` hem tüm Pin/Favori `MouseArea`'larını kapsayacak şekilde birleştirildi.
- **Kural:** Tam kart/kapsayıcı `MouseArea` her zaman kardeş butonlardan **önce** (ilk çocuk) tanımlanmalıdır.
- **Test:** `tests/test_qml/test_faz3_academic_ux.py::test_card_pin_and_favorite_buttons_toggle_without_opening_drawer`

### 2. Çekmece üst çubuğunda uzun dosya adının butonlarla çakışması (2026-12-28)
- **Belirti:** `InspectorTopBar.qml` içindeki PDF dosya adı kapsülü sağdaki Pin, Favori ve Kapat butonlarının üstüne biniyordu.
- **Kök sebep:** Sol kapsül `implicitWidth: urlRow.implicitWidth + 16` ile sınırsız büyüyor, metinde `elide` bulunmuyordu.
- **Çözüm:** Sağ eylem grubuna `id: rightActions` verildi; sol `urlPill` genişliği `Math.min(urlRow.implicitWidth + 16, Math.max(80, rightActions.x - 26))` ile sınırlandı ve iç metne `elide: Text.ElideRight` eklendi.
- **Kural:** Üst çubuklarda sol ve sağ kardeş öğeler varsa sol metin/kapsül genişliği sağdaki eylem grubunun `x` konumuna göre sınırlandırılmalı ve `elide` taşımalıdır.
- **Test:** `tests/test_qml/test_faz3_academic_ux.py::test_inspector_top_bar_url_pill_never_overlaps_action_buttons`

---

## Ağ & Qt

### 3. YouTube ve uzak kapak resimlerinin yüklenmemesi (`Bağlantı kapandı`, 2026-12-28)
- **Belirti:** Vitrin kartlarında YouTube kapakları yerine boş koyu kutu görünüyor, konsola `QQuickImage: Bağlantı kapandı` (`RemoteHostClosedError`) düşüyordu.
- **Kök sebep:** Bu ağ/sunucu kombinasyonunda Qt'nin varsayılan HTTP/2 bağlantısı `i.ytimg.com` tarafından kapatılıyordu (HTTP/1.1 ile üçü de `NoError` döndü). Ayrıca `AppCard.qml` yedek gradyan banner'ı yalnızca `thumbnailUrl === ""` iken görünüyordu.
- **Çözüm:** `ui_qml/network_factory.py::Http1NetworkAccessManagerFactory` eklendi ve `main.py::_create_engine` içinde `install_http1_network_factory(engine)` ile bağlandı (`Http2AllowedAttribute = False`, referans GC'ye karşı `engine._http1_nam_factory`'de tutulur). `AppCard.qml` yedek banner'ı `thumbnailImg.status !== Image.Ready` koşuluna bağlandı; `thumbnailImg` `opacity` ile açılır ve `videoBadge` üstte kalır.
- **Kural:** Uzak URL'li `Image` bileşenlerinde yedek banner `status !== Image.Ready` koşuluna da bağlanmalı; QML motorunda `install_http1_network_factory(engine)` ve Python GC referansı korunmalıdır.
- **Test:** `tests/test_qml/test_faz3_academic_ux.py::test_http1_network_factory_disables_http2`

### 4. `QWebChannel` 14 satırlık `has no notify signal` konsol uyarısı (2026-12-27)
- **Belirti:** Uygulama açılışında `QQuickWebEngineProfile`, `QWebEngineClientHints` ve `QWebEngineExtensionManager` property'leri için 14 satır uyarı basılıyordu.
- **Kök sebep:** `WebChannel`'a kaydedilen `PdfWebBridge` üzerinde `profile` (`QQuickWebEngineProfile`) bir `@Property` olarak tanımlıydı; `QWebChannel` tüm alt Chromium nesnelerini JS'ye açmaya çalışıyordu.
- **Çözüm:** `profile` property'si `@Slot(result=QObject) def webProfile(self)` olarak değiştirildi; `PdfReaderView.qml` `bridge.pdf.web.webProfile()` çağırır.
- **Kural:** `QWebChannel` ile JS'ye açılan köprü nesnelerinde ağır Qt/Chromium nesnelerini `@Property` olarak değil `@Slot` olarak sunun.
- **Test:** `tests/test_qml/test_workspaces.py::test_pdf_web_bridge_exposes_profile_as_slot_not_property`

---

## PDF.js Okuyucu (`assets/pdfviewer/`)

### 5. `90°` döndürmede vurgu, altı çizili ve notların dönmemesi (2026-12-27)
- **Belirti:** PDF `90°` döndürülünce sarı vurgular ve çizimler `0°` konumunda kalarak dikey metni yatay kesiyordu; ayrıca PDF'in kendi `/Rotate` değeri eziliyordu.
- **Kök sebep:** `annotations.js` SVG katmanını ve not pinlerini `0°` uzayda çiziyor, `app.js` ise `rotate` komutunda `loadDocument` çağırarak belgeyi baştan yüklüyordu.
- **Çözüm:** Saf `assets/pdfviewer/coords.js` eklendi (`toViewPoint`, `toBasePoint`, `transformPolygon`, `viewDimensions`). `annotations.js` tüm çizimleri ve not pinlerini döndürülmüş görünüm uzayında çizer; `selection.js`, not ekleme ve alan işaretleme yeni çizimleri kanonik `0°` uzaya çevirip saklar. `app.js::applyRotation()` PDF'i baştan yüklemeden `(pageRotations[i] + rotation) % 360` ile yerinde döndürür.
- **Kural:** PDF anotasyon koordinatları her zaman kanonik `0°` uzayda saklanır, `coords.js` ile `page.rotate + rotation` açısına dönüştürülür.
- **Test:** `tests/test_qml/test_pdf_viewer_coords.py::test_coords_js_transforms_and_roundtrips_all_rotations`

### 6. Çift sayfa görünüm modunun çalışmaması (2026-12-27)
- **Belirti:** Çift sayfa düğmesine basıldığında sayfalar yan yana gelmek yerine alt alta diziliyordu.
- **Kök sebep:** `viewer.css` kırılgan `flex-wrap: wrap` + `%10` yan boşluk kullanıyor, `setSpread` ise mevcut zoom'u (`fitMode = "custom"`) koruyordu.
- **Çözüm:** `viewer.css` içinde `.spread-odd` ve `.spread-even` kesin 2 sütunlu CSS Grid'e (`display: grid; grid-template-columns: repeat(2, max-content);`) çevrildi; `app.js` `setSpread` komutunda `fitMode = "width"` uygulayarak iki sayfayı anında ekrana sığdırır.
- **Kural:** Çok sütunlu PDF sayfa yerleşiminde `flex-wrap` yerine 2 sütunlu CSS Grid kullanın ve mod geçişinde sığdırmayı sıfırlayın.
- **Test:** `tests/test_qml/test_pdf_viewer_coords.py::test_spread_css_uses_two_column_grid_and_app_resets_fit_and_rotates_in_place`

### 7. `Ctrl+Wheel` yakınlaştırmada beyaz/ters/aynalı PDF görünümü (2026-12-27)
- **Belirti:** `Ctrl+Scroll` ile hızlı yakınlaştırırken sayfalar beyaza düşüyor veya metin ters/aynalı ve vurgular kaymış çıkıyordu.
- **Kök sebep:** `wheel` dinleyicisi her adımda devam eden `page.render(...)` görevlerini iptal etmeden aynı `<canvas>` üzerinde eşzamanlı yeni render başlatıyordu; PDF.js'in aynı `CanvasRenderingContext2D` bağlamındaki çakışması `canvas.width`'i sıfırlıyor ve Y-ekseni matrisini bozuyordu.
- **Çözüm:** `app.js` içinde `renderGen` + `renderTasks` + `cancelAllRenders()` eklendi (`RenderingCancelledException` temiz yakalanır). `renderSlot` ayrık yeni `<canvas>` ve `.textLayer` üzerinde çizip bitince `replaceWith` ile atomik değiştirir. `Ctrl+Wheel` anında `resizeSlots()` ile imleç odaklı CSS ölçekleme yapar ve `120 ms` debounced `rerenderVisible()` çalıştırır.
- **Kural:** PDF.js'te aynı `<canvas>` üzerinde eşzamanlı `page.render()` başlatmayın; ayrık canvas + iptal + debounce kullanın.
- **Test:** `tests/test_qml/test_pdf_viewer_coords.py::test_app_js_uses_detached_canvas_cancellation_and_debounced_wheel_zoom`

---

**İlgili sayfalar:** [[rules]] · [[qml_arayuz]] · [[pdfkit]] · [[log]]
