import QtQuick
import QtQuick.Controls
import "../components"
import "../theme"

// PDF.js okuyucu ust cubugu: sayfa atlama kutusu, genislige/sayfaya sigdirma, zoom,
// okuma temasi (Orijinal/Sepya/Gece), cift sayfa, dondurme, not/alan araclari ve disa aktarim.
Item {
    id: root

    property var resource: ({})
    property int currentPage: 0
    property int pageCount: 0
    property int zoomPercent: 100
    property bool sidePanelOpen: false
    property bool searchOpen: false
    property string toolMode: "select"       // select | note | area
    property string spreadMode: "single"     // single | odd | even
    property string readingTheme: "original" // original | sepia | dark

    signal toggleSidePanel()
    signal toggleSearch()
    signal pageJumpRequested(int zeroBasedPage)
    signal commandRequested(string cmd, var args)
    signal openInfoRequested()
    signal exportRequested()

    height: 52

    Row {
        anchors.left: parent.left
        anchors.leftMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8

        AppButton {
            text: "Vitrine Dön"
            iconName: "fa5s.arrow-left"
            variant: "ghost"
            onClicked: bridge.reader.closeReader()
        }

        Rectangle { width: 1; height: 18; color: Theme.borderSubtle; anchors.verticalCenter: parent.verticalCenter }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.resource && root.resource.title ? root.resource.title : ""
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBase
            font.weight: Font.DemiBold
            color: Theme.textPrimary
            elide: Text.ElideRight
            width: Math.max(60, Math.min(implicitWidth, root.width - rightRow.width - 200))
        }
    }

    Row {
        id: rightRow
        anchors.right: parent.right
        anchors.rightMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 5

        AppIconButton {
            iconName: "fa5s.columns"
            iconSize: 12
            tooltip: "Yan Panel"
            isActive: root.sidePanelOpen
            onClicked: root.toggleSidePanel()
        }

        AppIconButton {
            iconName: "fa5s.search"
            iconSize: 12
            tooltip: "Metinde Ara (Ctrl+F)"
            isActive: root.searchOpen
            onClicked: root.toggleSearch()
        }

        // Tiklanabilir / yazilabilir sayfa numarasi kutusu
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: 40
            height: 26
            radius: Theme.radiusXs
            color: Theme.bgSurface
            border.width: 1
            border.color: pageBox.activeFocus ? Theme.borderFocus : Theme.borderSubtle

            TextInput {
                id: pageBox
                anchors.fill: parent
                horizontalAlignment: TextInput.AlignHCenter
                verticalAlignment: TextInput.AlignVCenter
                color: Theme.textPrimary
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontXs
                text: root.pageCount > 0 ? String(root.currentPage + 1) : ""
                validator: IntValidator { bottom: 1; top: Math.max(1, root.pageCount) }
                onAccepted: {
                    const p = parseInt(text)
                    if (!isNaN(p) && p >= 1 && p <= root.pageCount)
                        root.pageJumpRequested(p - 1)
                    focus = false
                }
            }
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.pageCount > 0 ? "/ " + root.pageCount : ""
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontXs
            color: Theme.textMuted
        }

        Rectangle { width: 1; height: 18; color: Theme.borderSubtle; anchors.verticalCenter: parent.verticalCenter }

        AppIconButton {
            iconName: "fa5s.search-minus"
            iconSize: 11
            tooltip: "Uzaklaştır (Ctrl+-)"
            onClicked: root.commandRequested("zoomOut", ({}))
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.zoomPercent + "%"
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontXs
            color: Theme.textMuted
            width: 34
            horizontalAlignment: Text.AlignHCenter
        }

        AppIconButton {
            iconName: "fa5s.search-plus"
            iconSize: 11
            tooltip: "Yakınlaştır (Ctrl++)"
            onClicked: root.commandRequested("zoomIn", ({}))
        }

        AppIconButton {
            iconName: "fa5s.arrows-alt-h"
            iconSize: 11
            tooltip: "Genişliğe Sığdır (Ctrl+0)"
            onClicked: root.commandRequested("fitWidth", ({}))
        }

        AppIconButton {
            iconName: "fa5s.expand"
            iconSize: 11
            tooltip: "Sayfaya Sığdır"
            onClicked: root.commandRequested("fitPage", ({}))
        }

        Rectangle { width: 1; height: 18; color: Theme.borderSubtle; anchors.verticalCenter: parent.verticalCenter }

        AppIconButton {
            iconName: "fa5s.adjust"
            iconSize: 12
            tooltip: "Okuma Teması: " + (root.readingTheme === "original" ? "Orijinal" : (root.readingTheme === "sepia" ? "Sepya" : "Gece"))
            isActive: root.readingTheme !== "original"
            onClicked: {
                const order = ["original", "sepia", "dark"]
                const next = order[(order.indexOf(root.readingTheme) + 1) % order.length]
                root.commandRequested("setReadingTheme", { theme: next })
            }
        }

        AppIconButton {
            iconName: "fa5s.book-open"
            iconSize: 11
            tooltip: root.spreadMode === "single" ? "Çift Sayfa Görünümü" : "Tek Sayfa Görünümü"
            isActive: root.spreadMode !== "single"
            onClicked: root.commandRequested("setSpread", { mode: root.spreadMode === "single" ? "odd" : "single" })
        }

        AppIconButton {
            iconName: "fa5s.redo"
            iconSize: 11
            tooltip: "90 derece döndür"
            onClicked: root.commandRequested("rotate", ({}))
        }

        AppIconButton {
            iconName: "fa5s.comment-alt"
            iconSize: 11
            tooltip: "Not Ekle"
            isActive: root.toolMode === "note"
            onClicked: root.commandRequested("setTool", { mode: root.toolMode === "note" ? "select" : "note" })
        }

        AppIconButton {
            iconName: "fa5s.crop-alt"
            iconSize: 11
            tooltip: "Alan İşaretle (Şekil/Tablo/Formül)"
            isActive: root.toolMode === "area"
            onClicked: root.commandRequested("setTool", { mode: root.toolMode === "area" ? "select" : "area" })
        }

        Rectangle { width: 1; height: 18; color: Theme.borderSubtle; anchors.verticalCenter: parent.verticalCenter }

        AppIconButton {
            iconName: "fa5s.quote-left"
            iconSize: 11
            tooltip: "Atıf / Kaynak Bilgisi"
            onClicked: root.openInfoRequested()
        }

        AppIconButton {
            iconName: "fa5s.file-export"
            iconSize: 11
            tooltip: "Alıntı ve Notları Dışa Aktar"
            onClicked: root.exportRequested()
        }

        AppIconButton {
            iconName: "fa5s.external-link-alt"
            iconSize: 11
            tooltip: "Sistem Görüntüleyicisinde Aç"
            onClicked: {
                const target = root.resource && (root.resource.pdfFileUrl || root.resource.url)
                if (target) bridge.reader.openResourceUrl(target)
            }
        }
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.borderSubtle
    }
}
