import QtQuick
import "../components"
import "../theme"

Column {
    id: root
    spacing: 16

    readonly property var tgState: bridge.settings.telegram.state
    readonly property bool syncEnabled: Boolean(tgState.enabled)
    readonly property bool isConfigured: Boolean(tgState.configured)
    readonly property bool taskInstalled: Boolean(tgState.startupTaskInstalled)
    readonly property bool taskSupported: Boolean(tgState.startupTaskSupported)
    readonly property bool hasBotToken: Boolean(tgState.hasBotToken)
    property bool editingToken: false
    property bool draftEnabled: false

    function reloadDrafts() {
        tokenInput.text = ""
        editingToken = false
        chatIdInput.text = tgState.chatId || ""
        draftEnabled = Boolean(tgState.enabled)
    }

    Component.onCompleted: reloadDrafts()
    onVisibleChanged: {
        if (!visible) {
            tokenInput.text = ""
            editingToken = false
        }
    }

    Connections {
        target: bridge.settings.telegram
        function onChatDetected(detectedChatId, _senderName) {
            if (detectedChatId)
                chatIdInput.text = detectedChatId
        }
    }

    Text {
        text: "Telegram Gelen Kutusu"
        font.family: Theme.fontHeading
        font.pixelSize: Theme.fontMd
        font.weight: Font.DemiBold
        color: Theme.textPrimary
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "Telefondan kendi Telegram botuna gönderdiğin linkleri, notları, #etiketleri, DOI/arXiv kimliklerini "
              + "ve PDF dosyalarını (en fazla 20 MB) doğrudan Gelen Kutusuna aktarır. Ücretsiz host gerekmez."
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSm
        color: Theme.textSecondary
    }

    // 1. Kart: Bot Bağlantısı
    Rectangle {
        width: parent.width
        implicitHeight: connCol.implicitHeight + 28
        radius: Theme.radiusMd
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderSubtle

        Column {
            id: connCol
            anchors.fill: parent
            anchors.margins: 14
            spacing: 12

            Text {
                width: parent.width
                wrapMode: Text.Wrap
                text: "Hızlı kurulum: Telegram'da @BotFather > /newbot > token'ı yapıştır > kendi botuna /start yaz > \"Doğrula ve Sohbeti Bul\"."
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontXs
                color: Theme.textMuted
            }

            Column {
                width: parent.width
                spacing: 6
                Text {
                    text: "Bot Token"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontXs
                    font.weight: Font.DemiBold
                    color: Theme.textSecondary
                }
                Row {
                    visible: root.hasBotToken && !root.editingToken
                    width: parent.width
                    spacing: 8

                    Rectangle {
                        width: parent.width - tokenActionRow.width - 8
                        height: 36
                        radius: Theme.radiusSm
                        color: Theme.bgSurface
                        border.width: 1
                        border.color: Theme.borderSubtle

                        Row {
                            anchors.left: parent.left
                            anchors.leftMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 8

                            AppIcon {
                                anchors.verticalCenter: parent.verticalCenter
                                name: "fa5s.lock"
                                size: 12
                                color: Theme.statusCompleted
                            }

                            Text {
                                objectName: "telegramTokenHintText"
                                anchors.verticalCenter: parent.verticalCenter
                                text: "Token kayıtlı (" + (root.tgState.tokenHint || "****") + ")"
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSm
                                color: Theme.textPrimary
                            }
                        }
                    }

                    Row {
                        id: tokenActionRow
                        spacing: 6
                        AppButton {
                            objectName: "telegramChangeTokenButton"
                            text: "Değiştir"
                            variant: "secondary"
                            onClicked: {
                                tokenInput.text = ""
                                root.editingToken = true
                                tokenInput.forceActiveFocus()
                            }
                        }
                        AppButton {
                            objectName: "telegramClearButton"
                            text: "Kaldır"
                            variant: "ghost"
                            onClicked: {
                                tokenInput.text = ""
                                root.editingToken = false
                                root.draftEnabled = false
                                bridge.settings.telegram.clearConfig()
                            }
                        }
                    }
                }

                Row {
                    visible: !root.hasBotToken || root.editingToken
                    width: parent.width
                    spacing: 8
                    Rectangle {
                        width: root.editingToken ? (parent.width - cancelTokenBtn.width - 8) : parent.width
                        height: 36
                        radius: Theme.radiusSm
                        color: Theme.bgSurface
                        border.width: 1
                        border.color: tokenInput.activeFocus ? Theme.borderFocus : Theme.borderSubtle

                        TextInput {
                            id: tokenInput
                            objectName: "telegramTokenInput"
                            anchors.fill: parent
                            anchors.margins: 8
                            verticalAlignment: TextInput.AlignVCenter
                            echoMode: TextInput.Password
                            clip: true
                            color: Theme.textPrimary
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontBase
                            Keys.onShortcutOverride: (event) => event.accepted = (event.key === Qt.Key_Escape)

                            Text {
                                anchors.fill: parent
                                verticalAlignment: Text.AlignVCenter
                                text: "123456:ABC-DEF..."
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontBase
                                color: Theme.textMuted
                                visible: !tokenInput.text
                            }
                        }
                    }

                    AppButton {
                        id: cancelTokenBtn
                        visible: root.editingToken
                        text: "Vazgeç"
                        variant: "secondary"
                        onClicked: {
                            tokenInput.text = ""
                            root.editingToken = false
                        }
                    }
                }
            }

            Column {
                width: parent.width
                spacing: 6
                Text {
                    text: "İzinli Chat ID"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontXs
                    font.weight: Font.DemiBold
                    color: Theme.textSecondary
                }
                Row {
                    width: parent.width
                    spacing: 8
                    Rectangle {
                        width: parent.width - detectBtn.width - 8
                        height: 36
                        radius: Theme.radiusSm
                        color: Theme.bgSurface
                        border.width: 1
                        border.color: chatIdInput.activeFocus ? Theme.borderFocus : Theme.borderSubtle

                        TextInput {
                            id: chatIdInput
                            objectName: "telegramChatIdInput"
                            anchors.fill: parent
                            anchors.margins: 8
                            verticalAlignment: TextInput.AlignVCenter
                            clip: true
                            color: Theme.textPrimary
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontBase
                            Keys.onShortcutOverride: (event) => event.accepted = (event.key === Qt.Key_Escape)

                            Text {
                                anchors.fill: parent
                                verticalAlignment: Text.AlignVCenter
                                text: "Örn. 123456789"
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontBase
                                color: Theme.textMuted
                                visible: !chatIdInput.text
                            }
                        }
                    }

                    AppButton {
                        id: detectBtn
                        objectName: "telegramDetectButton"
                        text: "Doğrula ve Sohbeti Bul"
                        iconName: "fa5s.search"
                        variant: "secondary"
                        onClicked: bridge.settings.telegram.testAndDetectChat(tokenInput.text.trim())
                    }
                }
            }

            Row {
                spacing: 8
                AppButton {
                    objectName: "telegramAutoToggle"
                    text: root.draftEnabled ? "Otomatik Eşitleme: Açık" : "Otomatik Eşitleme: Kapalı"
                    iconName: root.draftEnabled ? "fa5s.toggle-on" : "fa5s.toggle-off"
                    variant: root.draftEnabled ? "subtle" : "secondary"
                    onClicked: root.draftEnabled = !root.draftEnabled
                }
                AppButton {
                    objectName: "telegramSaveButton"
                    text: "Kaydet"
                    iconName: "fa5s.save"
                    variant: "primary"
                    onClicked: {
                        bridge.settings.telegram.saveConfig(
                            tokenInput.text.trim(),
                            chatIdInput.text.trim(),
                            root.draftEnabled
                        )
                        tokenInput.text = ""
                        root.editingToken = false
                    }
                }
            }
        }
    }

    // 2. Kart: Durum ve Elle Eşitleme
    Rectangle {
        width: parent.width
        implicitHeight: statusCol.implicitHeight + 28
        radius: Theme.radiusMd
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderSubtle

        Column {
            id: statusCol
            anchors.fill: parent
            anchors.margins: 14
            spacing: 10

            Row {
                spacing: 8
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 8
                    height: 8
                    radius: 4
                    color: (root.syncEnabled && root.isConfigured) ? Theme.statusCompleted : Theme.textMuted
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.isConfigured
                          ? (root.tgState.botUsername ? "Bot: @" + root.tgState.botUsername : "Bot yapılandırıldı")
                          : "Bot henüz yapılandırılmadı"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    font.weight: Font.DemiBold
                    color: Theme.textPrimary
                }
            }

            Text {
                width: parent.width
                wrapMode: Text.Wrap
                text: "Son eşitleme: " + (root.tgState.lastSyncText || "Henüz eşitlenmedi")
                      + " · Sonuç: " + (root.tgState.lastSummary || "Henüz kayıt yok")
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontXs
                color: Theme.textSecondary
            }

            AppButton {
                objectName: "telegramSyncButton"
                text: bridge.settings.telegram.isSyncing ? "Eşitleniyor..." : "Şimdi Eşitle"
                iconName: "fa5s.sync-alt"
                variant: "primary"
                enabledState: root.isConfigured && !bridge.settings.telegram.isSyncing
                onClicked: bridge.settings.telegram.syncNow(true)
            }
        }
    }

    // 3. Kart: Windows Başlangıç Görevi
    Rectangle {
        width: parent.width
        implicitHeight: startupCol.implicitHeight + 28
        radius: Theme.radiusMd
        color: Theme.bgElevated
        border.width: 1
        border.color: Theme.borderSubtle

        Column {
            id: startupCol
            anchors.fill: parent
            anchors.margins: 14
            spacing: 10

            Row {
                spacing: 8
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 8
                    height: 8
                    radius: 4
                    color: root.taskInstalled ? Theme.statusCompleted : Theme.textMuted
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.taskInstalled ? "Windows Başlangıç Görevi: Kurulu" : "Windows Başlangıç Görevi: Kurulu Değil"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    font.weight: Font.DemiBold
                    color: Theme.textPrimary
                }
            }

            Text {
                width: parent.width
                wrapMode: Text.Wrap
                text: "Kurulu olduğunda bilgisayar açıldıktan 30 saniye sonra ve her 30 dakikada bir uygulama kapalıyken bile "
                      + "Telegram kuyruğunu sessizce SQLite veritabanına aktarır. Yönetici izni istemez."
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontXs
                color: Theme.textSecondary
            }

            AppButton {
                objectName: "telegramStartupTaskButton"
                text: root.taskInstalled ? "Windows Başlangıç Görevini Kaldır" : "Windows Başlangıç Görevini Kur"
                iconName: root.taskInstalled ? "fa5s.trash-alt" : "fa5s.clock"
                variant: root.taskInstalled ? "secondary" : "primary"
                enabledState: root.taskSupported
                onClicked: bridge.settings.telegram.setStartupTaskEnabled(!root.taskInstalled)
            }
        }
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "Gizlilik ve sınırlar: Bot Token ve Chat ID yalnızca yerel user_settings.json dosyasında saklanır (veritabanı yedeklerine girmez). "
              + "Yalnızca kayıtlı Chat ID'den gelen mesajlar kabul edilir. Telegram Bot API okunmamış mesajları en fazla 24 saat tutar; "
              + "ileride cPanel PHP webhook relay eklemek için kuyruk katmanı soyutlanmıştır."
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontXs
        color: Theme.textMuted
    }
}
