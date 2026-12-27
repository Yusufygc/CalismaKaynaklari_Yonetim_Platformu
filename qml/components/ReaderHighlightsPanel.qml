import QtQuick
import QtQuick.Controls
import "../theme"

// HTML makale okuyucusunun sag tarafindaki alinti listesi ve hizli silme paneli.
Rectangle {
    id: root

    property var resource: ({})
    readonly property var items: (root.resource && root.resource.highlights) ? root.resource.highlights : []

    color: Theme.bgSidebar

    Rectangle {
        anchors.left: parent.left
        width: 1
        height: parent.height
        color: Theme.borderSubtle
    }

    Column {
        anchors.fill: parent
        anchors.leftMargin: 1
        spacing: 0

        Item {
            width: parent.width
            height: 40

            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "Alıntılar (" + root.items.length + ")"
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSm
                font.weight: Font.DemiBold
                color: Theme.textPrimary
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: Theme.borderSubtle
            }
        }

        Item {
            width: parent.width
            height: parent.height - 40

            ListView {
                id: highlightsList
                anchors.fill: parent
                clip: true
                topMargin: 8
                bottomMargin: 8
                spacing: 6
                model: root.items
                ScrollBar.vertical: ScrollBar {}

                delegate: Rectangle {
                    id: rowCard
                    required property var modelData
                    width: highlightsList.width - 16
                    x: 8
                    implicitHeight: rowCol.implicitHeight + 14
                    radius: Theme.radiusSm
                    color: Theme.bgElevated
                    border.width: 1
                    border.color: Theme.borderSubtle

                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: 3
                        color: rowCard.modelData.color || Theme.accent
                    }

                    Column {
                        id: rowCol
                        anchors.fill: parent
                        anchors.margins: 8
                        anchors.leftMargin: 12
                        spacing: 3

                        Row {
                            width: parent.width
                            Text {
                                width: parent.width - 20
                                text: rowCard.modelData.label || "Alıntı"
                                font.family: Theme.fontFamily
                                font.pixelSize: 10
                                font.weight: Font.Bold
                                color: Theme.textMuted
                            }
                            AppIconButton {
                                objectName: "readerDeleteHighlightButton"
                                iconName: "fa5s.trash"
                                iconSize: 9
                                implicitWidth: 18
                                implicitHeight: 18
                                tooltip: "Sil"
                                onClicked: bridge.annotations.deleteHighlight("html:" + rowCard.modelData.id)
                            }
                        }

                        Text {
                            width: parent.width
                            text: rowCard.modelData.content || ""
                            wrapMode: Text.Wrap
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontXs
                            color: Theme.textPrimary
                        }

                        Text {
                            width: parent.width
                            visible: Boolean(rowCard.modelData.comment)
                            text: "Yorum: " + rowCard.modelData.comment
                            wrapMode: Text.Wrap
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontXs
                            font.italic: true
                            color: Theme.accentText
                        }
                    }
                }
            }

            Text {
                anchors.centerIn: parent
                width: parent.width - 28
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                visible: highlightsList.count === 0
                text: "Henüz alıntı yok. Metin seçip renge tıklayarak ekleyebilirsin."
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSm
                color: Theme.textMuted
            }
        }
    }
}
