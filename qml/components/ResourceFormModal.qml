import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../theme"

Item {
    id: root
    objectName: "resourceFormModal"

    property bool isOpen: false
    property int resourceId: 0
    property var selectedTagIds: []
    property bool isScraping: false
    property string loadedUrl: ""  // düzenlemede forma ilk yüklenen adres (kopya uyarısı yalnız değişince çıkar)

    readonly property string detectedKind: bridge.library.intake.classifyInput(urlInput.text)
    readonly property bool isAcademicId: detectedKind === "doi" || detectedKind === "arxiv" || detectedKind === "isbn" || detectedKind === "pmid"

    readonly property string academicHint: {
        if (!isAcademicId) return ""
        const names = { doi: "DOI", arxiv: "arXiv", isbn: "ISBN", pmid: "PMID" }
        return names[detectedKind] + " algılandı — «Hızlı Ekle» künyeyi ve açık erişimli PDF'i otomatik getirir."
    }

    // Adres alanının altındaki uyarı: biçim hatası ya da aynı adresin zaten kayıtlı olması ("" = uyarı yok).
    readonly property string urlHint: {
        const value = urlInput.text.trim()
        if (value === "" || value === root.loadedUrl) return ""
        const isHttpOrFile = /^(https?:\/\/[^\s\/]+\.[^\s]+|file:\/\/\/.+)$/i.test(value)
        if (isHttpOrFile) {
            const duplicate = bridge.library.duplicateTitleFor(value, root.resourceId)
            return duplicate !== "" ? "Bu bağlantı zaten kayıtlı: " + duplicate : ""
        }
        if (root.isAcademicId) return ""
        return "Adres http:// ya da https:// ile başlamalı (ya da DOI / arXiv / ISBN gir)."
    }

    signal closed()

    anchors.fill: parent
    visible: opacity > 0
    opacity: isOpen ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Theme.animFast } }

    function openForNew() {
        resourceId = 0
        loadedUrl = ""
        urlInput.text = ""
        titleInput.text = ""
        categoryCombo.currentIndex = 0
        statusCombo.currentIndex = 0
        priorityCombo.currentIndex = 1
        selectedTagIds = []
        isScraping = false
        isOpen = true
    }

    function openForEdit(res) {
        resourceId = res.id
        loadedUrl = (res.url || "").trim()
        urlInput.text = res.url || ""
        titleInput.text = res.title || ""
        
        // Kategori index bul
        var catIndex = 0
        for (var i = 0; i < bridge.settings.categories.length; i++) {
            if (bridge.settings.categories[i].id === res.categoryId) {
                catIndex = i + 1
                break
            }
        }
        categoryCombo.currentIndex = catIndex

        // Durum index bul
        var statuses = ["INBOX", "PLANNED", "IN_PROGRESS", "COMPLETED"]
        var sIdx = statuses.indexOf(res.status)
        statusCombo.currentIndex = sIdx >= 0 ? sIdx : 0

        priorityCombo.currentIndex = Math.max(0, Math.min(3, (res.priority || 2) - 1))
        selectedTagIds = res.tags ? res.tags.map(function(t) { return t.id }) : []
        isScraping = false
        isOpen = true
    }

    Connections {
        target: bridge.library.intake
        function onIdentifierResolved(ok, _id) {
            if (ok && root.isOpen)
                root.closeModal()
        }
    }

    // Karartma Perdesi
    Rectangle {
        anchors.fill: parent
        color: Theme.overlayBg
        MouseArea {
            anchors.fill: parent
            onClicked: root.closeModal()
        }
    }

    // Modal Pencere Kutusu
    Rectangle {
        id: dialogBox
        width: 520
        implicitHeight: dialogCol.implicitHeight + 40
        anchors.centerIn: parent
        radius: Theme.radiusLg
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderStrong

        // Pencere içi tıklamalar (boş alan, pasif düğme) alttaki karartma perdesine düşüp formu kapatmasın.
        MouseArea { anchors.fill: parent }

        Column {
            id: dialogCol
            width: parent.width
            padding: 24
            spacing: 16

            // Başlık & Kapat
            Item {
                width: parent.width - 48
                height: Math.max(titleText.implicitHeight, closeButton.height)

                Text {
                    id: titleText
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.resourceId > 0 ? "Kaynağı Düzenle" : (bridge.workspace.isAcademic ? "Yeni Makale Ekle" : "Yeni Kaynak Ekle")
                    font.family: Theme.fontHeading
                    font.pixelSize: Theme.fontLg
                    font.weight: Font.Bold
                    color: Theme.textPrimary
                }

                AppIconButton {
                    id: closeButton
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    iconName: "fa5s.times"
                    iconSize: 13
                    onClicked: root.closeModal()
                }
            }

            Rectangle {
                width: parent.width - 48
                height: 1
                color: Theme.borderSubtle
            }

            // 1. URL ve Otomatik Tarama Butonu
            Column {
                width: parent.width - 48
                spacing: 6

                Text {
                    text: "BAĞLANTI, DOI, arXiv VEYA ISBN"
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    color: Theme.textMuted
                }

                Row {
                    width: parent.width
                    spacing: 8

                    Rectangle {
                        width: parent.width - 128
                        height: 36
                        radius: Theme.radiusSm
                        color: Theme.bgSurface
                        border.width: 1
                        border.color: urlInput.activeFocus ? Theme.borderFocus : Theme.borderSubtle

                        TextInput {
                            id: urlInput
                            objectName: "resourceUrlInput"
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            verticalAlignment: TextInput.AlignVCenter
                            color: Theme.textPrimary
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontBase
                            clip: true

                            Text {
                                anchors.fill: parent
                                verticalAlignment: Text.AlignVCenter
                                text: "https://... · 10.1038/... · arXiv:2301.12345 · ISBN"
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSm
                                color: Theme.textMuted
                                visible: !urlInput.text && !urlInput.activeFocus
                            }
                        }
                    }

                    AppButton {
                        objectName: "fetchOrQuickAddButton"
                        text: root.isAcademicId
                              ? (bridge.library.intake.isResolving ? "Aranıyor..." : "Hızlı Ekle")
                              : (root.isScraping ? "Çekiliyor..." : "Bilgi Çek")
                        iconName: root.isAcademicId ? "fa5s.bolt" : "fa5s.magic"
                        variant: root.isAcademicId ? "primary" : "subtle"
                        implicitHeight: 36
                        enabledState: root.isAcademicId
                                      ? !bridge.library.intake.isResolving
                                      : (!root.isScraping && urlInput.text.length > 5)
                        onClicked: {
                            if (root.isAcademicId) {
                                const statuses = ["INBOX", "PLANNED", "IN_PROGRESS", "COMPLETED"]
                                const catId = (categoryCombo.currentIndex > 0 && categoryCombo.currentIndex <= bridge.settings.categories.length)
                                              ? bridge.settings.categories[categoryCombo.currentIndex - 1].id : 0
                                bridge.library.intake.addByIdentifier(
                                    urlInput.text, catId, statuses[statusCombo.currentIndex], priorityCombo.currentIndex + 1)
                            } else {
                                root.isScraping = true
                                bridge.library.scrapeUrl(urlInput.text)
                            }
                        }
                    }
                }

                Text {
                    objectName: "academicHintText"
                    width: parent.width
                    visible: root.academicHint !== "" && root.urlHint === ""
                    text: root.academicHint
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.accentText
                }

                Text {
                    objectName: "urlHintText"
                    width: parent.width
                    visible: root.urlHint !== ""
                    text: root.urlHint
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.dangerText
                }

                ResourceIntakeBar {
                    width: parent.width
                    resourceId: root.resourceId
                    onImportCompleted: root.closeModal()
                }
            }

            // 2. Başlık
            Column {
                width: parent.width - 48
                spacing: 6

                Text {
                    text: "BAŞLIK *"
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    color: Theme.textMuted
                }

                Rectangle {
                    width: parent.width
                    height: 36
                    radius: Theme.radiusSm
                    color: Theme.bgSurface
                    border.width: 1
                    border.color: titleInput.activeFocus ? Theme.borderFocus : Theme.borderSubtle

                    TextInput {
                        id: titleInput
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        verticalAlignment: TextInput.AlignVCenter
                        color: Theme.textPrimary
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontBase
                        clip: true

                        Text {
                            anchors.fill: parent
                            verticalAlignment: Text.AlignVCenter
                            text: bridge.workspace.isAcademic ? "Makale başlığı gir..." : "Kaynak başlığı gir..."
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontBase
                            color: Theme.textMuted
                            visible: !titleInput.text && !titleInput.activeFocus
                        }
                    }
                }

                Text {
                    objectName: "titleHintText"
                    width: parent.width
                    visible: titleInput.text.trim() === "" && urlInput.text.trim() !== "" && !root.isScraping
                    text: "Başlık gerekli: «Bilgi Çek» ile doldurabilir ya da kendin yazabilirsin."
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textMuted
                }
            }

            // 3. Kategori & Durum & Öncelik
            Row {
                width: parent.width - 48
                spacing: 12

                // Kategori Seçici
                Column {
                    width: (parent.width - 24) / 3
                    spacing: 6

                    Text {
                        text: "KATEGORİ"
                        font.family: Theme.fontFamily
                        font.pixelSize: 10
                        font.weight: Font.Bold
                        color: Theme.textMuted
                    }

                    AppComboBox {
                        id: categoryCombo
                        width: parent.width
                        model: {
                            var list = ["Kategorisiz"]
                            for (var i = 0; i < bridge.settings.categories.length; i++) {
                                list.push(bridge.settings.categories[i].name)
                            }
                            return list
                        }
                    }
                }

                // Durum Seçici
                Column {
                    width: (parent.width - 24) / 3
                    spacing: 6

                    Text {
                        text: "DURUM"
                        font.family: Theme.fontFamily
                        font.pixelSize: 10
                        font.weight: Font.Bold
                        color: Theme.textMuted
                    }

                    AppComboBox {
                        id: statusCombo
                        width: parent.width
                        model: ["Gelen Kutusu", "Planlandı", "Devam Eden", "Tamamlandı"]
                    }
                }

                // Öncelik
                Column {
                    width: (parent.width - 24) / 3
                    spacing: 6

                    Text {
                        text: "ÖNCELİK"
                        font.family: Theme.fontFamily
                        font.pixelSize: 10
                        font.weight: Font.Bold
                        color: Theme.textMuted
                    }

                    AppComboBox {
                        id: priorityCombo
                        width: parent.width
                        model: ["1 - Düşük", "2 - Normal", "3 - Yüksek", "4 - Acil"]
                    }
                }
            }

            // 3b. Etiketler (varsa)
            Column {
                visible: bridge.settings.tags.length > 0
                width: parent.width - 48
                spacing: 6

                Text {
                    text: "ETİKETLER"
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    color: Theme.textMuted
                }

                Flow {
                    width: parent.width
                    spacing: 6

                    Repeater {
                        model: bridge.settings.tags

                        delegate: AppFilterChip {
                            required property var modelData
                            objectName: "formTagChip"
                            text: "#" + modelData.name
                            isSelected: root.selectedTagIds.indexOf(modelData.id) !== -1
                            onClicked: {
                                const next = root.selectedTagIds.slice()
                                const idx = next.indexOf(modelData.id)
                                if (idx >= 0) next.splice(idx, 1)
                                else next.push(modelData.id)
                                root.selectedTagIds = next
                            }
                        }
                    }
                }
            }

            // 4. Butonlar (Vazgeç & Kaydet) - sağa hizalı
            Item {
                width: parent.width - 48
                height: actionButtonsRow.implicitHeight

                Row {
                    id: actionButtonsRow
                    anchors.right: parent.right
                    spacing: 8

                    AppButton {
                        text: "Vazgeç"
                        variant: "ghost"
                        onClicked: root.closeModal()
                    }

                    AppButton {
                        text: root.resourceId > 0 ? "Güncellemeleri Kaydet" : "Kaydet ve Ekle"
                        iconName: "fa5s.check"
                        variant: "primary"
                        enabledState: titleInput.text.trim().length > 0
                        onClicked: root.submitForm()
                    }
                }
            }
        }
    }

    Connections {
        target: bridge.library
        function onUrlScraped(metadata) {
            root.isScraping = false
            // Kazıyıcı başlığı `og_title` anahtarıyla döndürür (`title` yalnızca eski/yedek ad).
            const scrapedTitle = metadata ? (metadata.og_title || metadata.title) : ""
            if (scrapedTitle && !titleInput.text) {
                titleInput.text = scrapedTitle
            }
        }
    }

    function closeModal() {
        isOpen = false
        closed()
    }

    function submitForm() {
        var statuses = ["INBOX", "PLANNED", "IN_PROGRESS", "COMPLETED"]
        var selectedStatus = statuses[statusCombo.currentIndex]

        var catId = 0
        if (categoryCombo.currentIndex > 0 && categoryCombo.currentIndex <= bridge.settings.categories.length) {
            catId = bridge.settings.categories[categoryCombo.currentIndex - 1].id
        }

        var data = {
            "title": titleInput.text.trim(),
            "url": urlInput.text.trim(),
            "category_id": catId,
            "status": selectedStatus,
            "priority": priorityCombo.currentIndex + 1,
            "tag_ids": root.selectedTagIds
        }

        if (root.resourceId > 0) {
            data["id"] = root.resourceId
        }

        // Kayıt reddedilirse (kopya/geçersiz adres) form açık kalır: girilenler kaybolmaz.
        if (bridge.library.saveResource(data))
            closeModal()
    }
}
