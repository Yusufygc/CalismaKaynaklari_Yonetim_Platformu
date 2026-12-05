import QtQuick
import QtQuick.Layouts
import "../components"
import "../theme"

// Gelen Kutusu ayiklama: kayitlar tek tek; K/sağ ok tut, D/sol ok sil, Z geri al, O baglantiyi ac, Esc bitir.
// Durum ve kararlar bridge.triage'ta; bu gorunum yalnizca cizer ve tuslari iletir.
Item {
    id: root
    objectName: "triageView"

    readonly property var triage: bridge.triage
    readonly property var card: triage.current

    function close() {
        triage.finish()
        bridge.setCurrentView("showcase")
    }

    function openLink() {
        if (card.url)
            bridge.reader.openResourceUrl(card.url)
    }

    focus: visible
    // Kenar cubugundan baska sayfaya gecilirse de oturum biter: bekleyen silmeler kaybolmasin.
    onVisibleChanged: visible ? forceActiveFocus() : triage.finish()

    // main.qml'deki genel "Esc" kisayolu once yakalamasin: ayiklamada Esc bitirir.
    Keys.onShortcutOverride: (event) => event.accepted = (event.key === Qt.Key_Escape)

    Keys.onPressed: function (event) {
        if (event.key === Qt.Key_Escape) {
            root.close()
        } else if (event.key === Qt.Key_K || event.key === Qt.Key_Right) {
            triage.keep()
        } else if (event.key === Qt.Key_D || event.key === Qt.Key_Left) {
            triage.drop()
        } else if (event.key === Qt.Key_Z) {
            triage.undo()
        } else if (event.key === Qt.Key_O) {
            root.openLink()
        } else {
            return
        }
        event.accepted = true
    }

    Rectangle {
        anchors.fill: parent
        color: Theme.bgBase
    }

    // Ust bant: grup ve ilerleme
    RowLayout {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 20
        spacing: 12

        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontMd
            color: Theme.textPrimary
            text: triage.done
                  ? "Ayıklama tamamlandı"
                  : triage.groupName + " · " + triage.groupPosition + "/" + triage.groupSize
                    + "   (toplam " + (triage.position + 1) + "/" + triage.total + ")"
        }

        AppButton {
            text: "Grubu atla"
            variant: "ghost"
            visible: !triage.done
            onClicked: triage.skipGroup()
        }

        AppButton {
            text: "Bitir"
            variant: "secondary"
            onClicked: root.close()
        }
    }

    // Kart
    Rectangle {
        id: cardBox
        visible: !triage.done
        anchors.top: header.bottom
        anchors.topMargin: 24
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(parent.width - 40, 760)
        // Uzun kartta karar dugmeleri ekran disina tasmasin: kalan alana sigdir, icerik kirpilir.
        height: Math.min(cardColumn.implicitHeight + 40,
                         root.height - header.y - header.height - 24 - 20 - decisions.height - 24)
        clip: true
        radius: Theme.radiusLg
        color: Theme.bgSurface
        border.color: Theme.borderSubtle

        ColumnLayout {
            id: cardColumn
            anchors.fill: parent
            anchors.margins: 20
            spacing: 10

            RowLayout {
                spacing: 8
                Text {
                    text: card.site || ""
                    color: Theme.textSecondary
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                }
                FreshnessBadge {
                    label: card.freshnessLabel || ""
                    band: card.freshnessBand || "normal"
                }
                Text {
                    visible: !!card.author
                    text: "· " + (card.author || "")
                    color: Theme.textSecondary
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                }
            }

            Text {
                Layout.fillWidth: true
                text: card.title || ""
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                color: Theme.textPrimary
                font.family: Theme.fontHeading
                font.pixelSize: Theme.fontLg
            }

            Text {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 0
                visible: text !== ""
                text: card.content || ""
                wrapMode: Text.Wrap
                elide: Text.ElideRight
                clip: true
                color: Theme.textSecondary
                font.family: Theme.fontReading
                font.pixelSize: Theme.fontBase
            }

            RowLayout {
                spacing: 8
                AppButton {
                    text: "Bağlantıyı aç (O)"
                    iconName: "fa5s.external-link-alt"
                    variant: "ghost"
                    visible: !!card.url
                    onClicked: root.openLink()
                }
                AppButton {
                    text: "Gönderiyi aç"
                    iconName: "fa5b.linkedin"
                    variant: "ghost"
                    visible: !!card.postUrl && card.postUrl !== card.url
                    onClicked: bridge.reader.openResourceUrl(card.postUrl)
                }
            }
        }
    }

    // Kararlar
    RowLayout {
        id: decisions
        visible: !triage.done
        anchors.top: cardBox.bottom
        anchors.topMargin: 20
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 12

        AppButton {
            text: "Sil (D / sol ok)"
            iconName: "fa5s.trash-alt"
            variant: "danger"
            onClicked: triage.drop()
        }
        AppButton {
            text: "Geri al (Z)"
            iconName: "fa5s.undo"
            variant: "ghost"
            enabledState: triage.canUndo
            onClicked: triage.undo()
        }
        AppButton {
            objectName: "triageKeepButton"
            text: "Tut (K / sağ ok)"
            iconName: "fa5s.check"
            variant: "primary"
            onClicked: triage.keep()
        }
    }

    // Ozet
    ColumnLayout {
        objectName: "triageSummary"
        visible: triage.done
        anchors.centerIn: parent
        spacing: 14

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: triage.keptCount + " kaynak tutuldu, " + triage.deletedCount + " kaynak silinecek."
            color: Theme.textPrimary
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontLg
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 12
            AppButton {
                text: "Geri al (Z)"
                variant: "ghost"
                enabledState: triage.canUndo
                onClicked: triage.undo()
            }
            AppButton {
                text: "Kütüphaneye dön"
                variant: "primary"
                onClicked: root.close()
            }
        }
    }
}
