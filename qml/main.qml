import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "theme"
import "components"
import "dialogs"
import "pdf"
import "views"

ApplicationWindow {
    id: window
    visible: true
    width: 1280
    height: 800
    minimumWidth: 960
    minimumHeight: 600
    title: "PKM — Kaynak Yönetim Platformu"
    color: Theme.bgBase

    // Derin baglanti ya da ikinci uygulama ornegi: pencereyi one getir.
    Connections {
        target: bridge
        function onWindowActivationRequested() {
            window.show()
            if (window.visibility === Window.Minimized)
                window.showNormal()
            window.raise()
            window.requestActivate()
        }
    }

    // Bridge'den tema durumunu reaktif senkronize et
    Connections {
        target: bridge
        function onIsDarkThemeChanged(isDark) {
            Theme.isDark = isDark
        }
    }

    // Ayarlar > Görünüm: renk teması ve yazı tipi çifti
    Connections {
        target: bridge.settings
        function onPaletteChanged() { Theme.paletteId = bridge.settings.paletteId }
        function onFontPairChanged() { Theme.fontPairId = bridge.settings.fontPairId }
    }

    Component.onCompleted: {
        Theme.isDark = bridge.isDarkTheme
        Theme.paletteId = bridge.settings.paletteId
        Theme.fontPairId = bridge.settings.fontPairId

        // Pencere konumu hic kaydedilmiyor (QSettings yok) -- her acilis sifirdan.
        // Qt/Windows'un varsayilan yerlestirmesi coklu-ekran/DPI degisikliginde
        // ekran disina dusebiliyor; acilista birincil ekrana gore elle ortala.
        // Boyut kullanilabilir alana (gorev cubugu ve baslik cubugu dusulmus) sigdirilir: kucuk/yuksek olcekli ekranda
        // (ornegin 1280x800 mantiksal) 800 px'lik pencere tasar, Windows geometriyi reddedip uyari basar.
        const frameAllowance = 48
        const titleBarAllowance = 32  // x/y istemci alanini gosterir; baslik cubugu bunun ustune biner
        width = Math.floor(Math.max(minimumWidth, Math.min(width, Screen.desktopAvailableWidth - frameAllowance)))
        height = Math.floor(Math.max(minimumHeight, Math.min(height, Screen.desktopAvailableHeight - frameAllowance - titleBarAllowance)))
        x = Math.floor(Screen.virtualX + (Screen.desktopAvailableWidth - width) / 2)
        y = Math.floor(Screen.virtualY + titleBarAllowance + (Screen.desktopAvailableHeight - height - titleBarAllowance) / 2)
    }

    // Klavye Kısayolları
    Shortcut {
        sequence: "Esc"
        onActivated: {
            if (updateDialog.opened && !bridge.update.isDownloading) {
                updateDialog.close()
            } else if (formModal.isOpen) {
                formModal.closeModal()
            } else if (showcaseView.selectionCount > 0 && bridge.currentView === "showcase") {
                showcaseView.clearSelection()
            } else if (bridge.library.isDrawerOpen) {
                bridge.library.closeDrawer()
            }
        }
    }

    Item {
        anchors.fill: parent

        // Ana Gövde Düzeni (Sol Sidebar + Çalışma Alanı)
        Row {
            anchors.fill: parent
            spacing: 0

            // 1. Sol Sidebar
            AppSidebar {
                id: sidebar
                height: parent.height
                onNavSelected: function(viewName) {
                    bridge.setCurrentView(viewName)
                }
                onFilterSelected: function(statusKey, isFav) {
                    showcaseView.selectedStatus = statusKey
                    showcaseView.favoriteOnly = isFav
                    showcaseView.updateFilters()
                }
            }

            // 2. Ana Çalışma Alanı (Workspace)
            Item {
                id: workspace
                width: parent.width - sidebar.width
                height: parent.height
                clip: true

                // Sayfa 1: Bağlantı Vitrini
                ShowcaseView {
                    id: showcaseView
                    anchors.fill: parent
                    visible: bridge.currentView === "showcase"
                    rightInset: bridge.currentView === "showcase" ? inspectorDrawer.width * inspectorDrawer.reveal : 0
                    onNewResourceRequested: formModal.openForNew()
                    onFiltersCleared: {
                        sidebar.activeStatusFilter = "ALL"
                        sidebar.isFavoriteFilter = false
                    }
                }

                // Sayfa 2: Okuyucu Görünümü
                ReaderView {
                    id: readerView
                    anchors.fill: parent
                    visible: bridge.currentView === "reader"
                }

                // Sayfa 3: Bilgi Havuzu
                KnowledgePoolView {
                    id: knowledgeView
                    anchors.fill: parent
                    visible: bridge.currentView === "knowledge"
                }

                // Sayfa 4: Ayarlar
                SettingsView {
                    id: settingsView
                    anchors.fill: parent
                    visible: bridge.currentView === "settings"
                }

                // Sayfa 5: Makale Market
                ArticleMarketView {
                    id: articleMarketView
                    anchors.fill: parent
                    visible: bridge.currentView === "articleMarket"
                }

                // Sayfa 6: Native PDF Okuyucu
                PdfReaderView {
                    id: pdfReaderView
                    anchors.fill: parent
                    visible: bridge.currentView === "pdfReader"
                }

                // Sayfa 7: Kullanım Kılavuzu
                GuideView {
                    id: guideView
                    anchors.fill: parent
                    visible: bridge.currentView === "guide"
                }

                // Sayfa 8: Gelen Kutusu ayıklama
                TriageView {
                    anchors.fill: parent
                    visible: bridge.currentView === "triage"
                }
            }
        }

        // 3. Sağdan Açılan Inspector Drawer (Detay & Notlar)
        InspectorDrawer {
            id: inspectorDrawer
            anchors.top: parent.top
            // Vitrinde çekmece üst çubuğun altından başlar: kayıttan sonra açılsa da "Yeni Ekle" örtülmez.
            anchors.topMargin: bridge.currentView === "showcase" ? showcaseView.topBarHeight : 0
            anchors.bottom: parent.bottom
            onEditRequested: function(res) {
                formModal.openForEdit(res)
            }
        }

        // 4. Yeni / Düzenle Kaynak Modalı
        ResourceFormModal {
            id: formModal
        }

        // Güncelleme Modalı
        UpdateDialog {
            id: updateDialog
        }

        Connections {
            target: bridge.update
            function onUpdateDialogRequested() {
                updateDialog.open()
            }
        }

        // 5. Toast Bildirim Rozeti (Sağ Altta Modern Bildirim)
        Rectangle {
            id: toast
            property string message: ""
            property string toastType: "info"

            anchors.right: parent.right
            anchors.rightMargin: 24
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 24
            z: 9999
            implicitWidth: toastRow.implicitWidth + 24
            implicitHeight: 38
            radius: Theme.radiusSm
            color: Theme.tooltipBg
            border.width: 1
            border.color: toastType === "error" ? Theme.danger : Theme.accent
            opacity: 0

            Behavior on opacity { NumberAnimation { duration: Theme.animFast } }

            Row {
                id: toastRow
                anchors.centerIn: parent
                spacing: 8

                AppIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: toast.toastType === "error" ? "fa5s.exclamation-circle" : "fa5s.check-circle"
                    size: 14
                    color: toast.toastType === "error" ? Theme.danger : Theme.accent
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: toast.message
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontBase
                    color: Theme.textOnAccent
                }
            }

            Timer {
                id: toastTimer
                interval: 3000
                onTriggered: toast.opacity = 0
            }

            function show(type, msg) {
                toastType = type
                message = msg
                opacity = 1
                toastTimer.restart()
            }
        }

        Connections {
            target: bridge
            function onNotificationEmitted(type, msg) {
                toast.show(type, msg)
            }
        }

        // 5b. Toplu PDF / klasör içe aktarma ilerleme kapsülü
        Rectangle {
            id: batchPill
            objectName: "batchImportPill"
            visible: bridge.library.intake.isBatchRunning
            anchors.right: parent.right
            anchors.rightMargin: 24
            anchors.bottom: toast.top
            anchors.bottomMargin: 8
            z: 9998
            implicitWidth: batchRow.implicitWidth + 24
            implicitHeight: 34
            radius: Theme.radiusPill
            color: Theme.popoverBg
            border.width: 1
            border.color: Theme.accent

            Row {
                id: batchRow
                anchors.centerIn: parent
                spacing: 8

                AppIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "fa5s.file-import"
                    size: 13
                    color: Theme.accent
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "İçe aktarılıyor: " + bridge.library.intake.batchDone + " / " + bridge.library.intake.batchTotal
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textPrimary
                }
            }
        }

        // 6. Yerel PDF / Klasör / BibTeX-RIS Sürükle-Bırak
        DropArea {
            id: pdfDropArea
            anchors.fill: parent
            onDropped: function(drop) {
                if (!drop.hasUrls) return
                var urls = []
                for (var i = 0; i < drop.urls.length; i++)
                    urls.push(drop.urls[i].toString())
                bridge.library.intake.importPaths(urls)
            }
        }

        Rectangle {
            anchors.fill: parent
            visible: pdfDropArea.containsDrag
            z: 1000
            color: Theme.accentSubtle
            opacity: 0.94
            border.width: 2
            border.color: Theme.accent

            Column {
                anchors.centerIn: parent
                spacing: 12

                AppIcon {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: "fa5s.file-pdf"
                    size: 40
                    color: Theme.accent
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "PDF, klasör veya BibTeX/RIS dosyasını buraya bırak"
                    font.family: Theme.fontHeading
                    font.pixelSize: Theme.fontLg
                    font.weight: Font.DemiBold
                    color: Theme.accentText
                }
            }
        }
    }
}
