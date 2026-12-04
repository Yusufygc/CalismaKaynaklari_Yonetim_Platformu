import QtQuick
import "../theme"

// Kaydin yasi: "3 gün", "5 ay", "2 yıl". Bant: fresh (yesil) / normal / stale (soluk).
Rectangle {
    id: root
    objectName: "freshnessBadge"

    property string label: ""
    property string band: "normal"
    readonly property color tone: band === "fresh" ? Theme.statusCompleted
                                  : band === "stale" ? Theme.textMuted : Theme.textSecondary

    visible: label !== ""
    implicitWidth: badgeText.implicitWidth + 12
    implicitHeight: badgeText.implicitHeight + 4
    radius: Theme.radiusPill
    color: band === "fresh" ? Theme.statusCompletedBg : Theme.bgHover

    Text {
        id: badgeText
        anchors.centerIn: parent
        text: root.label
        color: root.tone
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontXs
    }
}
