.pragma library

// LinkedIn penceresini tiklaninca olusturur: WebEngine yalnizca gerektiginde yuklensin.
// Ayni anda tek pencere: ikinci tiklama (ayarlar + kutuphane dugmesi) acik olani one getirir.
var current = null
var COMPONENT_READY = 1 // Component.Ready: .pragma library icinde `Component` tipi tanimli degil

function openWindow(mode, properties) {
    if (current !== null) {
        current.raise()
        current.requestActivate()
        return current
    }
    var component = Qt.createComponent(Qt.resolvedUrl("LinkedInWindow.qml"))
    if (component.status !== COMPONENT_READY) {
        console.warn("LinkedIn penceresi yuklenemedi:", component.errorString())
        return null
    }
    var initial = properties || {}
    initial.mode = mode
    current = component.createObject(null, initial)
    current.closing.connect(function () { current = null })
    return current
}
