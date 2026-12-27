import QtQuick
import "../theme"

// Ayarlar > Matris: literatür matrisinin sütun sırası (Bilgi Havuzu > Matris'te ve dışa aktarmada, bridge.synthesis).
Column {
    id: root
    spacing: 16

    Text {
        text: "Literatür Matrisi"
        font.family: Theme.fontHeading
        font.pixelSize: Theme.fontMd
        font.weight: Font.DemiBold
        color: Theme.textPrimary
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "Matris, her makaleyi bir satırda ve her anlam etiketini bir sütunda gösterir. Sütunların sırasını buradan değiştirebilirsin; "
              + "Bilgi Havuzu'ndaki matris ve dışa aktarılan dosya aynı sırayı kullanır."
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSm
        color: Theme.textSecondary
    }

    Rectangle {
        width: parent.width
        implicitHeight: columnsCol.implicitHeight + 28
        radius: Theme.radiusMd
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderSubtle

        Column {
            id: columnsCol
            anchors.fill: parent
            anchors.margins: 14
            spacing: 6

            Row {
                width: parent.width
                Text {
                    width: parent.width - 60
                    text: "Sütun"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontXs
                    font.weight: Font.Bold
                    color: Theme.textMuted
                }
                Text {
                    width: 60
                    text: "Sıra"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontXs
                    font.weight: Font.Bold
                    color: Theme.textMuted
                }
            }

            Repeater {
                model: bridge.synthesis.columnSettings

                delegate: Rectangle {
                    id: columnRow
                    required property var modelData
                    required property int index
                    objectName: "matrixColumnRow"
                    width: columnsCol.width
                    height: 36
                    radius: Theme.radiusSm
                    color: Theme.bgSurface
                    border.width: 1
                    border.color: Theme.borderSubtle

                    Row {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        spacing: 0

                        Row {
                            width: parent.width - 70
                            height: parent.height
                            spacing: 8
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 8
                                height: 8
                                radius: 4
                                color: columnRow.modelData.color !== "" ? columnRow.modelData.color : Theme.textMuted
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: columnRow.modelData.name
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSm
                                color: Theme.textPrimary
                            }
                        }

                        Row {
                            width: 70
                            height: parent.height
                            spacing: 2
                            AppIconButton {
                                objectName: "moveColumnUp"
                                anchors.verticalCenter: parent.verticalCenter
                                iconName: "fa5s.chevron-up"
                                iconSize: 11
                                implicitWidth: 28
                                implicitHeight: 28
                                tooltip: "Yukarı taşı"
                                enabledState: columnRow.index > 0
                                opacity: columnRow.index > 0 ? 1 : 0.3
                                onClicked: bridge.synthesis.moveColumn(columnRow.modelData.key, -1)
                            }
                            AppIconButton {
                                objectName: "moveColumnDown"
                                anchors.verticalCenter: parent.verticalCenter
                                iconName: "fa5s.chevron-down"
                                iconSize: 11
                                implicitWidth: 28
                                implicitHeight: 28
                                tooltip: "Aşağı taşı"
                                enabledState: columnRow.index < bridge.synthesis.columnSettings.length - 1
                                opacity: columnRow.index < bridge.synthesis.columnSettings.length - 1 ? 1 : 0.3
                                onClicked: bridge.synthesis.moveColumn(columnRow.modelData.key, 1)
                            }
                        }
                    }
                }
            }
        }
    }

    AppButton {
        objectName: "resetMatrixOptionsButton"
        text: "Varsayılana dön"
        variant: "ghost"
        onClicked: bridge.synthesis.resetOptions()
    }
}
