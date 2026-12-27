import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import "../theme"

Item {
    id: root

    property int cardWidth: 280
    property int cardHeight: 290
    property bool isSimple: false
    property bool isSelected: false

    // Modelden gelen property'ler
    property int resourceId: model ? model.id : 0
    property string title: model ? model.title : ""
    property string url: model ? model.url : ""
    property string domain: model ? model.domain : ""
    property string categoryName: model ? model.categoryName : ""
    property string categoryColor: model ? model.categoryColor : Theme.fallbackCategoryColor
    property string status: model ? model.status : "INBOX"
    property string statusLabel: model ? model.statusLabel : ""
    property bool isPinned: model ? model.isPinned : false
    property bool isFavorite: model ? model.isFavorite : false
    property string description: model ? model.description : ""
    property string thumbnailUrl: model ? model.thumbnailUrl : ""
    property int readingMinutes: model ? model.readingMinutes : 0
    property string durationLabel: model ? model.durationLabel : ""
    property string freshnessLabel: model ? model.freshnessLabel : ""
    property string freshnessBand: model ? model.freshnessBand : "normal"
    property bool isVideo: model ? model.isVideo : false
    property bool hasPdf: model ? model.hasPdf : false
    property string paperMeta: model ? model.paperMeta : ""
    property real readingProgress: model ? model.readingProgress : 0
    property var tags: model ? model.tags : []

    signal clicked()
    signal ctrlClicked()
    signal contextMenuRequested(real mouseX, real mouseY)
    signal openRequested()
    signal pinToggled()
    signal favoriteToggled()

    width: cardWidth
    height: cardHeight

    // Kart Gövdesi (Hover animasyonlu)
    Rectangle {
        id: cardBody
        readonly property bool isHovered: mouseArea.containsMouse || simplePinMouse.containsMouse || simpleFavMouse.containsMouse || richPinMouse.containsMouse || richFavMouse.containsMouse
        anchors.fill: parent
        anchors.topMargin: isHovered ? 0 : 3
        anchors.bottomMargin: isHovered ? 3 : 0
        radius: Theme.radiusMd
        color: root.isSelected ? Theme.accentSubtle : (isHovered ? Theme.bgElevated : Theme.bgSurface)
        border.width: root.isSelected ? 2 : 1
        border.color: root.isSelected ? Theme.accent : (isHovered ? Theme.borderStrong : Theme.borderSubtle)
        clip: true

        Behavior on anchors.topMargin { NumberAnimation { duration: Theme.animFast; easing.type: Easing.OutCubic } }
        Behavior on anchors.bottomMargin { NumberAnimation { duration: Theme.animFast; easing.type: Easing.OutCubic } }
        Behavior on color { ColorAnimation { duration: Theme.animFast } }
        Behavior on border.color { ColorAnimation { duration: Theme.animFast } }

        // Kart Tıklama: ilk çocuk olduğu için Pin/Favori butonlarının altında kalır ve onların tıklamalarını yutmaz.
        MouseArea {
            id: mouseArea
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            cursorShape: Qt.PointingHandCursor
            onClicked: function(mouse) {
                if (mouse.button === Qt.RightButton)
                    root.contextMenuRequested(mouse.x, mouse.y)
                else if (mouse.modifiers & Qt.ControlModifier)
                    root.ctrlClicked()
                else
                    root.clicked()
            }
            onDoubleClicked: function(mouse) {
                if (mouse.button === Qt.LeftButton && !(mouse.modifiers & Qt.ControlModifier))
                    root.openRequested()
            }
        }

        // Sade modda sol kenar kategori şeridi
        Rectangle {
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: 3
            color: root.categoryColor
            visible: root.isSimple
        }

        Column {
            id: cardTopColumn
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            spacing: 0

            // 1a. Sade Mod Üst Çubuğu (Kategori + Domain + Pin/Favori)
            Item {
                width: parent.width
                height: 34
                visible: root.isSimple

                Row {
                    id: simpleLeftRow
                    anchors.left: parent.left
                    anchors.leftMargin: 10
                    anchors.right: simpleActionsRow.left
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 6
                    clip: true

                    AppBadge {
                        id: simpleCatBadge
                        visible: root.categoryName !== ""
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.categoryName
                        dotColor: root.categoryColor
                        badgeColor: Theme.badgeOverlay
                        borderColor: Qt.alpha(root.categoryColor, 0.4)
                        textColor: Theme.textPrimary
                    }

                    AppBadge {
                        id: simplePdfBadge
                        objectName: "pdfBadge"
                        visible: root.hasPdf
                        anchors.verticalCenter: parent.verticalCenter
                        text: "PDF"
                        badgeColor: Theme.accentSubtle
                        borderColor: Theme.accent
                        textColor: Theme.accentText
                    }

                    Text {
                        objectName: "cardPaperMeta"
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.paperMeta !== "" ? root.paperMeta : (root.hasPdf ? "Yerel PDF" : (root.domain ? root.domain : "Yerel Not"))
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: Theme.accentText
                        elide: Text.ElideRight
                        width: Math.max(0, simpleLeftRow.width
                            - (simpleCatBadge.visible ? simpleCatBadge.width + 6 : 0)
                            - (simplePdfBadge.visible ? simplePdfBadge.width + 6 : 0))
                    }
                }

                Row {
                    id: simpleActionsRow
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4

                    // Pin Butonu
                    Rectangle {
                        objectName: "cardPinButton"
                        width: 24
                        height: 24
                        radius: Theme.radiusPill
                        color: root.isPinned ? Qt.alpha(Theme.pin, 0.25) : Theme.backdropSubtle
                        border.width: 1
                        border.color: root.isPinned ? Theme.pin : "transparent"

                        AppIcon {
                            anchors.centerIn: parent
                            name: "fa5s.thumbtack"
                            size: 10
                            color: root.isPinned ? Theme.pin : Theme.textSecondary
                        }

                        MouseArea {
                            id: simplePinMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: function(mouse) {
                                mouse.accepted = true
                                root.pinToggled()
                            }
                        }
                    }

                    // Favori Butonu
                    Rectangle {
                        objectName: "cardFavoriteButton"
                        width: 24
                        height: 24
                        radius: Theme.radiusPill
                        color: root.isFavorite ? Qt.alpha(Theme.favorite, 0.25) : Theme.backdropSubtle
                        border.width: 1
                        border.color: root.isFavorite ? Theme.favorite : "transparent"

                        AppIcon {
                            anchors.centerIn: parent
                            name: "fa5s.heart"
                            size: 11
                            color: root.isFavorite ? Theme.favorite : Theme.textSecondary
                        }

                        MouseArea {
                            id: simpleFavMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: function(mouse) {
                                mouse.accepted = true
                                root.favoriteToggled()
                            }
                        }
                    }
                }
            }

            // 1b. Üst Görsel / Banner Alanı (Zengin Görünüm)
            Item {
                width: parent.width
                height: 120
                visible: !root.isSimple
                clip: true

                // Küçük Resim Yoksa veya Yüklenemediyse Şık Gradyan Banner
                Rectangle {
                    anchors.fill: parent
                    visible: root.thumbnailUrl === "" || thumbnailImg.status !== Image.Ready
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: Theme.gradientHeaderStart }
                        GradientStop { position: 1.0; color: Qt.alpha(root.categoryColor, Theme.isDark ? 0.25 : 0.15) }
                    }

                    // Arka plan filigran ikonu
                    AppIcon {
                        anchors.centerIn: parent
                        name: root.hasPdf ? "fa5s.file-pdf" : "fa5s.globe"
                        size: 38
                        color: Qt.alpha(Theme.textMuted, 0.25)
                    }
                }

                // Küçük Resim Varsa
                Image {
                    id: thumbnailImg
                    anchors.fill: parent
                    source: root.thumbnailUrl
                    fillMode: Image.PreserveAspectCrop
                    visible: root.thumbnailUrl !== ""
                    opacity: status === Image.Ready ? 1 : 0
                    smooth: true
                    cache: true
                }

                // Video: küçük resmin ortasında oynat simgesi
                Rectangle {
                    objectName: "videoBadge"
                    visible: root.isVideo
                    anchors.centerIn: parent
                    width: 40
                    height: 40
                    radius: 20
                    color: Theme.overlayBg
                    border.width: 1
                    border.color: Qt.alpha(Theme.textOnAccent, 0.6)
                    AppIcon {
                        anchors.centerIn: parent
                        anchors.horizontalCenterOffset: 1
                        name: "fa5s.play"
                        size: 14
                        color: Theme.textOnAccent
                    }
                }

                // Banner Alt Karartması (Görsel üstü metin okunurluğu için)
                Rectangle {
                    anchors.fill: parent
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "transparent" }
                        GradientStop { position: 1.0; color: Theme.thumbnailOverlay }
                    }
                }

                // Sol Üst: Kategori Rozeti
                AppBadge {
                    visible: root.categoryName !== ""
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.margins: 10
                    text: root.categoryName
                    dotColor: root.categoryColor
                    badgeColor: Theme.badgeOverlay
                    borderColor: Qt.alpha(root.categoryColor, 0.4)
                    textColor: Theme.textPrimary
                }

                // Sol Alt: PDF Rozeti
                AppBadge {
                    objectName: "pdfBadge"
                    visible: root.hasPdf
                    anchors.left: parent.left
                    anchors.bottom: parent.bottom
                    anchors.margins: 10
                    text: "PDF"
                    badgeColor: Theme.accentSubtle
                    borderColor: Theme.accent
                    textColor: Theme.accentText
                }

                // Sağ Üst: Pin & Favori Aksiyonları
                Row {
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 8
                    spacing: 4

                    // Pin Butonu
                    Rectangle {
                        objectName: "cardPinButton"
                        width: 26
                        height: 26
                        radius: Theme.radiusPill
                        color: root.isPinned ? Qt.alpha(Theme.pin, 0.25) : Theme.backdropSubtle
                        border.width: 1
                        border.color: root.isPinned ? Theme.pin : "transparent"

                        AppIcon {
                            anchors.centerIn: parent
                            name: "fa5s.thumbtack"
                            size: 11
                            color: root.isPinned ? Theme.pin : Theme.textOnAccent
                        }

                        MouseArea {
                            id: richPinMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: function(mouse) {
                                mouse.accepted = true
                                root.pinToggled()
                            }
                        }
                    }

                    // Favori Butonu
                    Rectangle {
                        objectName: "cardFavoriteButton"
                        width: 26
                        height: 26
                        radius: Theme.radiusPill
                        color: root.isFavorite ? Qt.alpha(Theme.favorite, 0.25) : Theme.backdropSubtle
                        border.width: 1
                        border.color: root.isFavorite ? Theme.favorite : "transparent"

                        AppIcon {
                            anchors.centerIn: parent
                            name: "fa5s.heart"
                            size: 12
                            color: root.isFavorite ? Theme.favorite : Theme.textOnAccent
                        }

                        MouseArea {
                            id: richFavMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: function(mouse) {
                                mouse.accepted = true
                                root.favoriteToggled()
                            }
                        }
                    }
                }
            }

            // 2. Kart İçerik Alanı
            Column {
                width: parent.width
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                padding: root.isSimple ? 10 : 12
                topPadding: root.isSimple ? 2 : 12
                bottomPadding: root.isSimple ? 2 : 12
                spacing: root.isSimple ? 3 : 6

                // Alan Adı ve Okuma Süresi (Sadece Zengin Görünümde)
                Row {
                    visible: !root.isSimple
                    spacing: 6
                    width: parent.width

                    AppIcon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: "fa5s.link"
                        size: 10
                        color: Theme.accent
                        visible: root.domain !== ""
                    }

                    Text {
                        objectName: "cardPaperMeta"
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.paperMeta !== "" ? root.paperMeta : (root.domain ? root.domain : "Yerel Not")
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        font.weight: Font.Medium
                        color: Theme.accentText
                        elide: Text.ElideRight
                        width: Math.min(implicitWidth, 160)
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: root.durationLabel !== ""
                        text: "• " + root.durationLabel
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: Theme.textMuted
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: root.durationLabel === "" && root.readingMinutes > 0
                        text: "• " + root.readingMinutes + " dk okuma"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: Theme.textMuted
                    }

                    FreshnessBadge {
                        anchors.verticalCenter: parent.verticalCenter
                        label: root.freshnessLabel
                        band: root.freshnessBand
                    }
                }

                // Başlık
                Text {
                    // Column'un padding'i çocukları kaydırır: genişlikten düşülmezse metin sağdan taşıp kırpılır.
                    width: parent.width - parent.leftPadding - parent.rightPadding
                    text: root.title
                    font.family: Theme.fontHeading
                    font.pixelSize: root.isSimple ? Theme.fontBase : (Theme.fontBase + 2)
                    font.weight: Font.DemiBold
                    color: Theme.textPrimary
                    lineHeight: root.isSimple ? 1.15 : 1.25
                    maximumLineCount: 2
                    wrapMode: Text.Wrap
                    elide: Text.ElideRight
                }

                // Kısa Açıklama
                Text {
                    width: parent.width - parent.leftPadding - parent.rightPadding
                    visible: root.description !== ""
                    text: root.description
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontXs
                    color: Theme.textSecondary
                    lineHeight: 1.2
                    maximumLineCount: root.isSimple ? 1 : 2
                    wrapMode: Text.Wrap
                    elide: Text.ElideRight
                }
            }

        }

        // PDF okuma ilerlemesi: kartin en altinda ince cubuk (okuma durumu olmayan kaynaklarda gorunmez).
        Rectangle {
            objectName: "readingProgressBar"
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            height: 3
            width: parent.width * Math.min(1, root.readingProgress)
            color: Theme.accent
            visible: root.readingProgress > 0
        }

        // 3. Kart Alt Barı (Durum ve Etiketler) -- Column disina alinip kartin
        // en altina sabitlendi (Column, icindeki bosluk-doldurucu Item'i alta
        // itmiyor; Layout.fillHeight RowLayout/ColumnLayout disinda no-op'tur).
        Item {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: root.isSimple ? 32 : 38

                Rectangle {
                    anchors.top: parent.top
                    width: parent.width
                    height: 1
                    color: Theme.borderSubtle
                }

                Row {
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    anchors.left: parent.left
                    anchors.right: selectionBadge.visible ? selectionBadge.left : parent.right
                    anchors.leftMargin: 12
                    anchors.rightMargin: selectionBadge.visible ? 8 : 12
                    spacing: 6
                    clip: true

                    // Durum Rozeti
                    AppBadge {
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.statusLabel
                        dotColor: {
                            if (root.status === "COMPLETED") return Theme.statusCompleted
                            if (root.status === "IN_PROGRESS") return Theme.statusInProgress
                            if (root.status === "PLANNED") return Theme.statusPlanned
                            return Theme.statusInbox
                        }
                        badgeColor: {
                            if (root.status === "COMPLETED") return Theme.statusCompletedBg
                            if (root.status === "IN_PROGRESS") return Theme.statusInProgressBg
                            if (root.status === "PLANNED") return Theme.statusPlannedBg
                            return Theme.statusInboxBg
                        }
                        textColor: Theme.textPrimary
                        borderColor: "transparent"
                    }

                    // İlk etiket (varsa)
                    AppBadge {
                        visible: root.tags && root.tags.length > 0
                        anchors.verticalCenter: parent.verticalCenter
                        text: (root.tags && root.tags.length > 0) ? ("#" + root.tags[0].name) : ""
                        badgeColor: Theme.bgHover
                        borderColor: Theme.borderSubtle
                        textColor: Theme.textSecondary
                    }

                    // Ek etiket sayısı rozeti (+2)
                    AppBadge {
                        visible: root.tags && root.tags.length > 1
                        anchors.verticalCenter: parent.verticalCenter
                        text: "+" + (root.tags.length - 1)
                        badgeColor: Theme.bgHover
                        borderColor: Theme.borderSubtle
                        textColor: Theme.textMuted
                    }

                    // Süre (video suresi varsa o, yoksa okuma suresi tahmini) - Sade modda yeterli genislik varsa
                    Text {
                        visible: root.isSimple && root.width >= 310 && root.durationLabel !== ""
                        anchors.verticalCenter: parent.verticalCenter
                        text: "• " + root.durationLabel
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: Theme.textMuted
                    }

                    Text {
                        visible: root.isSimple && root.width >= 310 && root.durationLabel === "" && root.readingMinutes > 0
                        anchors.verticalCenter: parent.verticalCenter
                        text: "• " + root.readingMinutes + " dk"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: Theme.textMuted
                    }

                    FreshnessBadge {
                        visible: root.isSimple && root.width >= 340 && root.freshnessLabel !== ""
                        anchors.verticalCenter: parent.verticalCenter
                        label: root.freshnessLabel
                        band: root.freshnessBand
                    }
                }

                Rectangle {
                    id: selectionBadge
                    objectName: "cardSelectionBadge"
                    visible: root.isSelected
                    anchors.right: parent.right
                    anchors.rightMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    width: 20
                    height: 20
                    radius: 10
                    color: Theme.accent

                    AppIcon {
                        anchors.centerIn: parent
                        name: "fa5s.check"
                        size: 10
                        color: Theme.textOnAccent
                    }
                }
            }
    }
}
