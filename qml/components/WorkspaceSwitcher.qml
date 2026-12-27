import QtQuick
import QtQuick.Controls
import "../theme"

// Sol menunun ustundeki Genel | Akademik calisma alani secici.
Item {
    id: root
    objectName: "workspaceSwitcher"

    property bool isCollapsed: false

    height: 44

    // Genis mod: iki esit sekme
    Rectangle {
        visible: !root.isCollapsed
        anchors.centerIn: parent
        width: parent.width - 16
        height: 32
        radius: Theme.radiusSm
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderSubtle

        Row {
            anchors.fill: parent
            anchors.margins: 3
            spacing: 3

            Rectangle {
                objectName: "workspaceGeneralButton"
                width: (parent.width - 3) / 2
                height: parent.height
                radius: Theme.radiusXs
                color: !bridge.workspace.isAcademic ? Theme.accentSubtle : (genMouse.containsMouse ? Theme.bgHover : "transparent")
                border.width: !bridge.workspace.isAcademic ? 1 : 0
                border.color: Theme.accent

                Row {
                    anchors.centerIn: parent
                    spacing: 5
                    AppIcon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: "fa5s.globe"
                        size: 11
                        color: !bridge.workspace.isAcademic ? Theme.accentText : Theme.textSecondary
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Genel"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        font.weight: !bridge.workspace.isAcademic ? Font.DemiBold : Font.Normal
                        color: !bridge.workspace.isAcademic ? Theme.accentText : Theme.textSecondary
                    }
                }

                MouseArea {
                    id: genMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: bridge.workspace.setMode("general")
                }
            }

            Rectangle {
                objectName: "workspaceAcademicButton"
                width: (parent.width - 3) / 2
                height: parent.height
                radius: Theme.radiusXs
                color: bridge.workspace.isAcademic ? Theme.accentSubtle : (acadMouse.containsMouse ? Theme.bgHover : "transparent")
                border.width: bridge.workspace.isAcademic ? 1 : 0
                border.color: Theme.accent

                Row {
                    anchors.centerIn: parent
                    spacing: 5
                    AppIcon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: "fa5s.graduation-cap"
                        size: 11
                        color: bridge.workspace.isAcademic ? Theme.accentText : Theme.textSecondary
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Akademik"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        font.weight: bridge.workspace.isAcademic ? Font.DemiBold : Font.Normal
                        color: bridge.workspace.isAcademic ? Theme.accentText : Theme.textSecondary
                    }
                }

                MouseArea {
                    id: acadMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: bridge.workspace.setMode("academic")
                }
            }
        }
    }

    // Daraltilmis mod: aktif alani gosteren tek gecis dugmesi
    AppIconButton {
        visible: root.isCollapsed
        anchors.centerIn: parent
        iconName: bridge.workspace.isAcademic ? "fa5s.graduation-cap" : "fa5s.globe"
        iconSize: 13
        implicitWidth: 34
        implicitHeight: 30
        isActive: true
        activeBgColor: Theme.accentSubtle
        iconColor: Theme.accentText
        tooltip: bridge.workspace.isAcademic ? "Akademik (Genel'e geç)" : "Genel (Akademik'e geç)"
        onClicked: bridge.workspace.setMode(bridge.workspace.isAcademic ? "general" : "academic")
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.borderSubtle
    }
}
