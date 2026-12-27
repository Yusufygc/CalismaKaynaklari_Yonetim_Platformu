import QtQuick
import QtQuick.Controls
import "../theme"

// Segmented kontrol içine oturan durum seçici düğmesi.
Rectangle {
    id: root

    property string text: ""
    property string statusKey: ""
    property color dotColor: "transparent"
    property bool isSelected: false
    signal clicked()

    implicitWidth: pillRow.implicitWidth + 14
    implicitHeight: 28
    radius: Theme.radiusXs

    color: {
        if (root.isSelected) return Qt.alpha(root.dotColor, 0.16)
        if (pillMouse.containsMouse) return Theme.bgHover
        return "transparent"
    }
    border.width: root.isSelected ? 1 : 0
    border.color: Qt.alpha(root.dotColor, 0.65)

    Behavior on color { ColorAnimation { duration: Theme.animFast } }

    Row {
        id: pillRow
        anchors.centerIn: parent
        spacing: 5

        Rectangle {
            width: 6
            height: 6
            radius: 3
            anchors.verticalCenter: parent.verticalCenter
            color: root.dotColor
            opacity: root.isSelected ? 1.0 : 0.75
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontXs
            font.weight: root.isSelected ? Font.DemiBold : Font.Normal
            color: root.isSelected ? Theme.textPrimary : Theme.textSecondary
        }
    }

    MouseArea {
        id: pillMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
