import QtQuick
import QtQuick.Window
import QtWebEngine
import "../components"
import "../theme"

// LinkedIn girisi (mode: "login") ya da kaydedilenler senkronu (mode: "sync").
// Giris LinkedIn'in kendi sayfasinda yapilir; uygulama sifreyi ve cerezleri hic gormez.
Window {
    id: win
    objectName: "linkedInWindow"

    property string mode: "login"
    property url startUrl: mode === "login"
                           ? "https://www.linkedin.com/login"
                           : "https://www.linkedin.com/my-items/saved-posts/"
    readonly property url savedPostsUrl: "https://www.linkedin.com/my-items/saved-posts/"

    property bool done: false
    property bool started: false
    property bool challenge: false
    property bool pending: false // bir parti okunuyor/isleniyor: ikinci okuma baslatilmaz
    property alias timerRunning: scrollTimer.running
    property int popupCount: 0

    width: 1000
    height: 780
    visible: true
    color: Theme.bgBase
    title: mode === "login" ? "LinkedIn hesabını bağla" : "LinkedIn kaydedilenler senkronu"

    function finish(reachedEnd) {
        if (done)
            return
        done = true
        scrollTimer.stop()
        readWatchdog.stop()
        if (mode === "sync")
            bridge.linkedin.finishSync(reachedEnd)
        win.close()
    }

    function armTimer() {
        if (done || challenge || pending)
            return
        // Insan hizinda: her kaydirma arasinda 1,5-4 sn rastgele bekleme.
        scrollTimer.interval = 1500 + Math.round(Math.random() * 2500)
        scrollTimer.restart()
    }

    function handleUrl(url) {
        var action = bridge.linkedin.urlAction(mode, url.toString())
        if (action === "connected") {
            bridge.linkedin.markConnected()
            done = true
            win.close()
        } else if (action === "expired") {
            done = true
            scrollTimer.stop()
            bridge.linkedin.sessionExpired()
            win.close()
        } else if (action === "challenge") {
            challenge = true
            scrollTimer.stop()
        } else if (action === "goto_saved") {
            web.url = savedPostsUrl
        } else if (action === "saved") {
            challenge = false
            if (!started) {
                started = true
                bridge.linkedin.startSync()
            }
            armTimer()
        }
    }

    onClosing: {
        if (!done && mode === "sync") {
            done = true
            scrollTimer.stop()
            bridge.linkedin.finishSync(false)
        }
        Qt.callLater(win.destroy)
    }

    Connections {
        target: win.mode === "sync" ? bridge.linkedin : null
        function onBatchProcessed(action) {
            win.pending = false
            if (win.done)
                return
            if (action === "stop")
                win.finish(false)
            else if (action === "end")
                win.finish(true) // liste sonu: sayfa dibinde art arda yeni gonderi gelmedi
            else
                win.armTimer() // dogrulama ekranindaysa armTimer bir sey yapmaz; "saved" adresi yeniden kurar
        }
    }

    property int readId: 0 // her okumanin kimligi: zaman asimindan sonra gelen gec yanit yok sayilir

    // Sayfa okuma sirasinda yeniden yuklenirse runJavaScript yaniti hic donmez; pencere sonsuza dek beklemesin.
    Timer {
        id: readWatchdog
        objectName: "readWatchdog"
        interval: 15000
        repeat: false
        onTriggered: {
            console.warn("LinkedIn tur: sayfa okumasi yanit vermedi, yeniden deneniyor")
            win.readId++
            win.pending = false
            win.armTimer()
        }
    }

    Timer {
        id: scrollTimer
        repeat: false
        onTriggered: {
            win.pending = true
            var id = ++win.readId
            readWatchdog.restart()
            web.runJavaScript(bridge.linkedin.extractScript, function (result) {
                if (id !== win.readId)
                    return
                readWatchdog.stop()
                if (win.done)
                    return
                var posts = result && result.posts ? result.posts : []
                // Yalnizca sayilar (gonderi metni yok): sayfalama takilirsa konsoldan izlenebilsin.
                console.info("LinkedIn tur: gonderi=" + posts.length + " acilan=" + (result ? result.clicked : "-")
                             + " dahaFazlaDugmesi=" + (result ? result.canLoadMore : "-")
                             + " sayfaSonu=" + (result ? result.atBottom : "-"))
                if (result && result.clicked > 0 && posts.length === 0) {
                    win.pending = false
                    win.armTimer() // "...daha fazla" acildi; metin bir sonraki turda okunur
                    return
                }
                bridge.linkedin.submitBatch(posts, !!(result && result.atBottom))
            })
        }
    }

    // Ust bant: durum ve ilerleme
    Rectangle {
        id: banner
        anchors.top: parent.top
        width: parent.width
        height: 44
        color: win.challenge ? Theme.dangerSubtle : Theme.bgElevated

        Text {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 16
            anchors.right: closeButton.left
            anchors.rightMargin: 12
            elide: Text.ElideRight
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSm
            color: win.challenge ? Theme.dangerText : Theme.textPrimary
            text: win.challenge
                  ? "LinkedIn doğrulama istiyor. Lütfen bu pencerede tamamlayın; senkron sonra devam eder."
                  : win.mode === "login"
                    ? "LinkedIn'e kendi giriş sayfasından giriş yapın. Şifreniz uygulamaya iletilmez."
                    : (win.started
                       ? bridge.linkedin.processedCount + " gönderi tarandı, " + bridge.linkedin.addedCount + " yeni kaynak eklendi"
                       : "Kaydedilenler açılıyor...")
        }

        AppButton {
            id: closeButton
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: 10
            text: win.mode === "sync" ? "Durdur" : "Kapat"
            variant: "secondary"
            onClicked: win.mode === "sync" ? win.finish(false) : win.close()
        }
    }

    WebEngineView {
        id: web
        anchors.top: banner.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        profile: bridge.linkedin.profile
        url: win.startUrl
        onUrlChanged: win.handleUrl(url)
        // Sayfanin actigi pencereler (ornegin "Google ile giris") ayni profille ayri pencerede acilir;
        // acan sayfayla baglanti (window.opener) korunur ki giris akisi geri donebilsin.
        onNewWindowRequested: function (request) {
            var popup = popupComponent.createObject(win)
            request.openIn(popup.view)
            win.popupCount++
        }
    }

    Component {
        id: popupComponent

        Window {
            id: popup
            property alias view: popupView
            width: 520
            height: 680
            visible: true
            color: Theme.bgBase
            title: popupView.title
            onClosing: Qt.callLater(popup.destroy)

            WebEngineView {
                id: popupView
                anchors.fill: parent
                profile: bridge.linkedin.profile
                onWindowCloseRequested: popup.close()
            }
        }
    }
}
