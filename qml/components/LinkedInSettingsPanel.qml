import QtQuick
import "../components"
import "../theme"
import "../linkedin/launcher.js" as LinkedIn

Column {
    id: root
    spacing: 16

    Text {
        text: "LinkedIn Kaydedilenler"
        font.family: Theme.fontHeading
        font.pixelSize: Theme.fontMd
        font.weight: Font.DemiBold
        color: Theme.textPrimary
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "LinkedIn'de kaydettiğiniz gönderileri kütüphaneye çeker. Giriş, uygulama içinde LinkedIn'in kendi sayfasında yapılır; şifreniz uygulamaya iletilmez, oturum yalnızca bu bilgisayarda saklanır. Senkronu yalnızca siz başlatırsınız."
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSm
        color: Theme.textSecondary
    }

    Rectangle {
        width: parent.width
        implicitHeight: cardCol.implicitHeight + 28
        radius: Theme.radiusMd
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderSubtle

        Column {
            id: cardCol
            anchors.fill: parent
            anchors.margins: 14
            spacing: 12

            Row {
                spacing: 12
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 32
                    height: 32
                    radius: Theme.radiusSm
                    color: Theme.accentSubtle
                    AppIcon {
                        anchors.centerIn: parent
                        name: "fa5b.linkedin"
                        size: 15
                        color: Theme.accent
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: bridge.linkedin.connected ? "Bağlı" : "Bağlı değil"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    font.weight: Font.DemiBold
                    color: Theme.textPrimary
                }
            }

            Row {
                spacing: 8

                AppButton {
                    objectName: "linkedInConnectButton"
                    visible: !bridge.linkedin.connected
                    text: "Bağlan"
                    iconName: "fa5s.sign-in-alt"
                    variant: "primary"
                    onClicked: LinkedIn.openWindow("login")
                }

                AppButton {
                    objectName: "linkedInSyncButton"
                    visible: bridge.linkedin.connected
                    text: bridge.linkedin.syncing ? "Senkronlanıyor..." : "Şimdi Senkronla"
                    iconName: "fa5s.sync-alt"
                    variant: "primary"
                    enabledState: !bridge.linkedin.syncing
                    onClicked: LinkedIn.openWindow("sync")
                }

                AppButton {
                    objectName: "linkedInDisconnectButton"
                    visible: bridge.linkedin.connected
                    text: "Oturumu Kapat"
                    iconName: "fa5s.sign-out-alt"
                    variant: "danger"
                    enabledState: !bridge.linkedin.syncing
                    onClicked: bridge.linkedin.disconnectAccount()
                }
            }
        }
    }
}
