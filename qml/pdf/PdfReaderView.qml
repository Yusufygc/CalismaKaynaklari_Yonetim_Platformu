import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtWebChannel
import QtWebEngine
import "../components"
import "../theme"

// PDF.js (`QtWebEngine`) tabanli Zotero tarzi PDF okuyucu.
Item {
    id: root
    objectName: "pdfReaderView"

    property var resource: bridge.reader.currentReaderResource
    readonly property int resourceId: resource && resource.id ? resource.id : 0
    readonly property string resourcePdfUrl: resource && resource.pdfFileUrl ? resource.pdfFileUrl : ""
    readonly property var webMetrics: bridge.pdf.web.metrics

    property bool sidePanelOpen: true
    property int sidePanelWidth: 300
    property bool searchOpen: false
    property string toolMode: "select"
    property string spreadMode: "single"
    property string readingTheme: "original"
    property bool textLayerMissing: false
    property bool textLayerBannerDismissed: false
    property int relinkTargetId: 0
    property string relinkQuote: ""

    function pushTheme() {
        bridge.pdf.web.syncTheme({
            "bg-base": String(Theme.bgBase),
            "bg-surface": String(Theme.bgSurface),
            "bg-elevated": String(Theme.bgElevated),
            "text-primary": String(Theme.textPrimary),
            "text-secondary": String(Theme.textSecondary),
            "text-muted": String(Theme.textMuted),
            "border-subtle": String(Theme.borderSubtle),
            "border-strong": String(Theme.borderStrong),
            "accent": String(Theme.accent),
            "accent-text": String(Theme.accentText),
            "popover-bg": String(Theme.popoverBg),
            "danger": String(Theme.danger),
            "danger-subtle": String(Theme.dangerSubtle),
            "font-family": Theme.fontFamily
        })
    }

    function sendCmd(cmd, args) {
        if (cmd === "setTool") toolMode = args.mode || "select"
        else if (cmd === "setSpread") spreadMode = args.mode || "single"
        else if (cmd === "setReadingTheme") readingTheme = args.theme || "original"
        bridge.pdf.web.sendCommand(cmd, args || ({}))
    }

    function syncDocument() {
        if (resourceId > 0 && resourcePdfUrl !== "")
            bridge.pdf.openDocument(resourceId)
        else
            bridge.pdf.closeDocument()
    }

    function openSearch() {
        searchOpen = true
        searchInput.forceActiveFocus()
        searchInput.selectAll()
    }

    function closeSearch() {
        searchOpen = false
        searchInput.text = ""
        sendCmd("clearSearch", ({}))
    }

    onResourceIdChanged: {
        relinkTargetId = 0
        toolMode = "select"
        closeSearch()
        sendCmd("setRelinkMode", { id: 0 })
        syncDocument()
    }
    onResourcePdfUrlChanged: syncDocument()

    Component.onCompleted: {
        pushTheme()
        syncDocument()
    }

    Connections {
        target: Theme
        function onIsDarkChanged() { root.pushTheme() }
        function onPaletteIdChanged() { root.pushTheme() }
    }

    Connections {
        target: bridge.pdf
        function onCurrentDocumentChanged() {
            const doc = bridge.pdf.currentDocument
            if (doc.documentId !== undefined) {
                root.textLayerMissing = doc.hasTextLayer === false
                root.textLayerBannerDismissed = false
            }
            const target = bridge.pdf.jumpTarget
            if (target && target.find) {
                root.searchOpen = true
                searchInput.text = target.find
            }
        }
        function onJumpTargetChanged() {
            const target = bridge.pdf.jumpTarget
            if (target && target.find) {
                root.searchOpen = true
                searchInput.text = target.find
            }
        }
    }

    Shortcut {
        sequences: [StandardKey.Find]
        enabled: root.visible
        onActivated: root.openSearch()
    }

    PaperInfoPopup {
        id: paperInfoPopup
        objectName: "paperInfoPopup"
        anchors.centerIn: Overlay.overlay
        resource: root.resource ?? ({})
    }

    FileDialog {
        id: exportDialog
        title: "Alıntı ve Notları Dışa Aktar"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Markdown (*.md)"]
        defaultSuffix: "md"
        onAccepted: if (root.resource) bridge.reader.exportResourceMarkdown(root.resource.id, selectedFile)
    }

    Column {
        anchors.fill: parent
        spacing: 0

        PdfTopBar {
            width: parent.width
            resource: root.resource
            currentPage: root.webMetrics.currentPage || 0
            pageCount: root.webMetrics.pageCount || (bridge.pdf.currentDocument.pageCount || 0)
            zoomPercent: root.webMetrics.zoomPercent || 100
            sidePanelOpen: root.sidePanelOpen
            searchOpen: root.searchOpen
            toolMode: root.toolMode
            spreadMode: root.spreadMode
            readingTheme: root.readingTheme
            onToggleSidePanel: root.sidePanelOpen = !root.sidePanelOpen
            onToggleSearch: root.searchOpen ? root.closeSearch() : root.openSearch()
            onPageJumpRequested: (page) => root.sendCmd("goToPage", { page: page })
            onCommandRequested: (cmd, args) => root.sendCmd(cmd, args)
            onOpenInfoRequested: paperInfoPopup.open()
            onExportRequested: exportDialog.open()
        }

        // Arama cubugu (Ctrl+F)
        Item {
            id: searchBar
            width: parent.width
            height: root.searchOpen ? 42 : 0
            visible: root.searchOpen
            clip: true

            Row {
                anchors.left: parent.left
                anchors.leftMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8

                Rectangle {
                    width: 300
                    height: 28
                    radius: Theme.radiusSm
                    color: Theme.bgSurface
                    border.width: 1
                    border.color: searchInput.activeFocus ? Theme.borderFocus : Theme.borderSubtle

                    TextInput {
                        id: searchInput
                        objectName: "searchInput"
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        verticalAlignment: TextInput.AlignVCenter
                        color: Theme.textPrimary
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontBase
                        clip: true
                        onAccepted: root.sendCmd("search", { query: text })
                        onTextChanged: searchDebounce.restart()
                        Keys.onEscapePressed: root.closeSearch()

                        Text {
                            anchors.fill: parent
                            verticalAlignment: Text.AlignVCenter
                            text: "Belgede ara..."
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSm
                            color: Theme.textMuted
                            visible: !searchInput.text
                        }
                    }
                }

                Timer {
                    id: searchDebounce
                    interval: 220
                    onTriggered: root.sendCmd("search", { query: searchInput.text })
                }

                Text {
                    objectName: "pdfSearchCount"
                    anchors.verticalCenter: parent.verticalCenter
                    visible: searchInput.text.trim().length > 0
                    text: (root.webMetrics.searchTotal || 0) > 0
                          ? (((root.webMetrics.searchActive >= 0 ? root.webMetrics.searchActive : 0) + 1) + " / " + root.webMetrics.searchTotal)
                          : "Sonuç yok"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontXs
                    color: (root.webMetrics.searchTotal || 0) > 0 ? Theme.textSecondary : Theme.dangerText
                }

                AppIconButton { iconName: "fa5s.chevron-up"; iconSize: 11; tooltip: "Önceki"; onClicked: root.sendCmd("searchPrev", ({})) }
                AppIconButton { iconName: "fa5s.chevron-down"; iconSize: 11; tooltip: "Sonraki"; onClicked: root.sendCmd("searchNext", ({})) }
                AppIconButton { iconName: "fa5s.times"; iconSize: 11; tooltip: "Kapat"; onClicked: root.closeSearch() }
            }

            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSubtle }
        }

        // Metin katmani uyarisi
        Item {
            id: textLayerBanner
            objectName: "noTextLayerBanner"
            readonly property bool shown: root.textLayerMissing && !root.textLayerBannerDismissed
            width: parent.width
            height: shown ? 40 : 0
            visible: shown
            clip: true

            Rectangle { anchors.fill: parent; color: Theme.statusInProgressBg }

            Row {
                anchors.left: parent.left
                anchors.leftMargin: 20
                anchors.right: dismissBannerButton.left
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 10

                AppIcon { anchors.verticalCenter: parent.verticalCenter; name: "fa5s.exclamation-triangle"; size: 13; color: Theme.statusInProgress }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 23
                    elide: Text.ElideRight
                    text: "Metin katmanı yok (taranmış PDF): seçim, alıntı ve arama çalışmaz. Sayfa notu ve alan işareti eklenebilir."
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textPrimary
                }
            }

            AppButton {
                id: dismissBannerButton
                anchors.right: parent.right
                anchors.rightMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                text: "Gizle"
                variant: "ghost"
                onClicked: root.textLayerBannerDismissed = true
            }

            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSubtle }
        }

        // Govde: yeniden boyutlandirilabilir yan panel + PDF.js WebEngineView
        Item {
            width: parent.width
            height: parent.height - 52 - searchBar.height - textLayerBanner.height
            clip: true

            PdfSidePanel {
                id: sidePanel
                objectName: "sidePanel"
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: root.sidePanelOpen ? root.sidePanelWidth : 0
                visible: root.sidePanelOpen
                resource: root.resource ?? ({})
                documentId: bridge.pdf.currentDocument.documentId || 0
                pageCount: root.webMetrics.pageCount || (bridge.pdf.currentDocument.pageCount || 0)
                currentPage: root.webMetrics.currentPage || 0
                onPageRequested: (page, _loc) => root.sendCmd("goToPage", { page: page })
                onRelinkRequested: (annotationId, quote) => {
                    root.relinkTargetId = annotationId
                    root.relinkQuote = quote
                    root.sendCmd("setRelinkMode", { id: annotationId })
                }
            }

            // Yan panel boyutlandirma ayiricisi
            Rectangle {
                id: splitter
                visible: root.sidePanelOpen
                anchors.left: sidePanel.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: 5
                color: splitterMouse.containsMouse || splitterMouse.pressed ? Theme.accentSubtle : "transparent"
                z: 10

                MouseArea {
                    id: splitterMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.SplitHCursor
                    property real startX: 0
                    property int startW: 300
                    onPressed: (mouse) => { startX = mouse.x; startW = root.sidePanelWidth }
                    onPositionChanged: (mouse) => {
                        if (!pressed) return
                        root.sidePanelWidth = Math.max(240, Math.min(520, startW + (mouse.x - startX)))
                    }
                }
            }

            WebChannel {
                id: pdfWebChannel
                Component.onCompleted: registerObject("pkmPdf", bridge.pdf.web)
            }

            WebEngineView {
                id: pdfWebView
                objectName: "pdfWebView"
                anchors.left: root.sidePanelOpen ? splitter.right : parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                profile: bridge.pdf.web.webProfile()
                webChannel: pdfWebChannel
                url: bridge.pdf.web.viewerUrl
                backgroundColor: Theme.bgBase
            }

            // Yetim alinti yeniden baglama bandi
            Rectangle {
                id: relinkBanner
                objectName: "relinkBanner"
                visible: root.relinkTargetId > 0
                z: 60
                anchors.top: parent.top
                anchors.topMargin: 10
                anchors.horizontalCenter: pdfWebView.horizontalCenter
                width: Math.min(pdfWebView.width - 40, relinkRow.implicitWidth + 24)
                height: 38
                radius: Theme.radiusPill
                color: Theme.popoverBg
                border.width: 1
                border.color: Theme.accent

                Row {
                    id: relinkRow
                    anchors.centerIn: parent
                    spacing: 10

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(400, implicitWidth)
                        elide: Text.ElideRight
                        text: "Sayfada yeni metni seç: “" + root.relinkQuote + "”"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSm
                        color: Theme.textPrimary
                    }

                    AppButton {
                        objectName: "cancelRelinkButton"
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Vazgeç"
                        variant: "ghost"
                        implicitHeight: 26
                        onClicked: {
                            root.relinkTargetId = 0
                            root.sendCmd("setRelinkMode", { id: 0 })
                        }
                    }
                }
            }
        }
    }
}
