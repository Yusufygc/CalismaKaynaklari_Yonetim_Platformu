.pragma library

// LinkedIn penceresini tiklaninca olusturur: WebEngine yalnizca gerektiginde yuklensin.
function openWindow(mode) {
    var component = Qt.createComponent(Qt.resolvedUrl("LinkedInWindow.qml"))
    if (component.status === Component.Ready)
        return component.createObject(null, { mode: mode })
    console.warn("LinkedIn penceresi yuklenemedi:", component.errorString())
    return null
}
