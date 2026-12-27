import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme"
import "../linkedin/launcher.js" as LinkedIn

Item {
    id: root

    property string searchQuery: ""
    property int selectedCategoryId: 0
    property string selectedStatus: "ALL"
    property bool favoriteOnly: false
    readonly property int topBarHeight: 64

    signal newResourceRequested()
    signal cardSelected(int resourceId)

    function updateFilters() {
        bridge.library.applyFilter(
            searchQuery,
            selectedCategoryId.toString(),
            "0",
            selectedStatus,
            favoriteOnly
        )
    }

    Column {
        anchors.fill: parent
        spacing: 0

        // 1. Üst Bar: Arama, Hızlı Kategori Seçimi & Yeni Ekle
        Item {
            width: parent.width
            height: root.topBarHeight

            // Sol Taraf: Arama Kutusu
            AppSearchBar {
                id: searchBar
                anchors.left: parent.left
                anchors.leftMargin: 24
                anchors.verticalCenter: parent.verticalCenter
                // Kucuk pencerede sagdaki dugmeleri ortmesin: kategori kutusuna en az 110 px birakarak daralir.
                width: Math.max(140, Math.min(280, rightActionsRow.x - 24 - 6 - 32 - 12 - 110 - 24))
                placeholder: "Kaynaklarda ara (başlık, not veya URL)..."
                // Yazarken her tuşta değil, duraklayınca süzülür (liste ve PDF içi arama her seferinde yeniden kurulmasın)
                onSearchChanged: function(q) {
                    root.searchQuery = q
                    searchDebounce.restart()
                }
                onSearchCleared: {
                    root.searchQuery = ""
                    searchDebounce.stop()
                    root.updateFilters()
                }
            }

            Timer {
                id: searchDebounce
                interval: 250
                onTriggered: root.updateFilters()
            }

            // PDF'lerin içindeki metinde de ara (yalnız Akademik alanda)
            AppIconButton {
                id: contentSearchToggle
                objectName: "contentSearchToggle"
                visible: bridge.workspace.isAcademic
                anchors.left: searchBar.right
                anchors.leftMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                iconName: "fa5s.file-pdf"
                iconSize: 14
                implicitWidth: 32
                implicitHeight: 32
                tooltip: bridge.library.searchInContent ? "PDF'lerin içinde de aranıyor (kapatmak için tıkla)" : "PDF'lerin içinde de ara"
                tooltipPosition: "bottom"
                isActive: bridge.library.searchInContent
                activeBgColor: Theme.accentSubtle
                iconColor: bridge.library.searchInContent ? Theme.accent : Theme.textSecondary
                onClicked: bridge.library.setSearchInContent(!bridge.library.searchInContent)
            }

            // Sağ Taraf: Görünüm Seçici & Yeni Ekle Aksiyonları
            Row {
                id: rightActionsRow
                anchors.right: parent.right
                anchors.rightMargin: 24
                anchors.verticalCenter: parent.verticalCenter
                spacing: 12

                // Görünüm Modu Seçici (Zengin / Sade Görünüm Kapsülü)
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    height: 32
                    width: 68
                    radius: Theme.radiusSm
                    color: Theme.bgElevated
                    border.width: 1
                    border.color: Theme.borderSubtle

                    Row {
                        anchors.centerIn: parent
                        spacing: 2

                        AppIconButton {
                            iconName: "fa5s.th-large"
                            iconSize: 12
                            implicitWidth: 30
                            implicitHeight: 26
                            tooltip: "Zengin Görünüm"
                            tooltipPosition: "bottom"
                            isActive: !bridge.isSimpleMode
                            activeBgColor: Theme.accentSubtle
                            iconColor: !bridge.isSimpleMode ? Theme.accent : Theme.textSecondary
                            onClicked: bridge.setSimpleMode(false)
                        }

                        AppIconButton {
                            iconName: "fa5s.th-list"
                            iconSize: 12
                            implicitWidth: 30
                            implicitHeight: 26
                            tooltip: "Sade Görünüm"
                            tooltipPosition: "bottom"
                            isActive: bridge.isSimpleMode
                            activeBgColor: Theme.accentSubtle
                            iconColor: bridge.isSimpleMode ? Theme.accent : Theme.textSecondary
                            onClicked: bridge.setSimpleMode(true)
                        }
                    }
                }

                // Gelen Kutusu ayiklama (yalnizca Gelen Kutusu bos degilken)
                AppButton {
                    objectName: "triageButton"
                    anchors.verticalCenter: parent.verticalCenter
                    visible: (bridge.library.stats.inbox || 0) > 0
                    text: "Ayıkla (" + (bridge.library.stats.inbox || 0) + ")"
                    iconName: "fa5s.filter"
                    variant: "secondary"
                    implicitHeight: 36
                    onClicked: {
                        bridge.triage.start()
                        bridge.setCurrentView("triage")
                    }
                }

                // LinkedIn kaydedilenler senkronu (yalnız Genel alanda ve hesap bağlıyken)
                AppButton {
                    objectName: "linkedInLibrarySyncButton"
                    anchors.verticalCenter: parent.verticalCenter
                    visible: bridge.linkedin.connected && !bridge.workspace.isAcademic
                    text: bridge.linkedin.syncing ? "Senkronlanıyor..." : "LinkedIn"
                    iconName: "fa5b.linkedin"
                    variant: "secondary"
                    implicitHeight: 36
                    enabledState: !bridge.linkedin.syncing
                    onClicked: LinkedIn.openWindow("sync")
                }

                // Yeni Kaynak Ekle Butonu
                AppButton {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Yeni Ekle"
                    iconName: "fa5s.plus"
                    variant: "primary"
                    implicitHeight: 36
                    onClicked: root.newResourceRequested()
                }
            }

            // Orta Alan: Kategori Filtresi (Açılır Kapanır Liste)
            Rectangle {
                id: categoryDropdownButton
                anchors.left: contentSearchToggle.right
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                height: 32
                width: Math.max(110, Math.min(220, rightActionsRow.x - x - 12))
                radius: Theme.radiusSm
                color: categoryPopup.visible ? Theme.accentSubtle : (dropdownMouse.containsMouse ? Theme.bgHover : Theme.bgSurface)
                border.width: 1
                border.color: categoryPopup.visible ? Theme.accent : Theme.borderSubtle

                Behavior on color { ColorAnimation { duration: Theme.animFast } }
                Behavior on border.color { ColorAnimation { duration: Theme.animFast } }

                readonly property var selectedCategory: {
                    for (var i = 0; i < bridge.settings.categories.length; i++) {
                        if (bridge.settings.categories[i].id === root.selectedCategoryId) return bridge.settings.categories[i]
                    }
                    return null
                }

                Row {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8

                    Rectangle {
                        visible: categoryDropdownButton.selectedCategory !== null
                        anchors.verticalCenter: parent.verticalCenter
                        width: 7
                        height: 7
                        radius: 3.5
                        color: categoryDropdownButton.selectedCategory ? (categoryDropdownButton.selectedCategory.color_hex || Theme.fallbackCategoryColor) : "transparent"
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - 20
                        elide: Text.ElideRight
                        text: categoryDropdownButton.selectedCategory ? categoryDropdownButton.selectedCategory.name : "Tüm Kategoriler"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSm
                        font.weight: root.selectedCategoryId !== 0 ? Font.DemiBold : Font.Normal
                        color: root.selectedCategoryId !== 0 ? Theme.accentText : Theme.textPrimary
                    }
                }

                AppIcon {
                    anchors.right: parent.right
                    anchors.rightMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    name: "fa5s.chevron-down"
                    size: 10
                    color: Theme.textMuted
                }

                MouseArea {
                    id: dropdownMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: categoryPopup.visible = !categoryPopup.visible
                }

                Popup {
                    id: categoryPopup
                    y: categoryDropdownButton.height + 4
                    width: Math.max(categoryDropdownButton.width, 240)
                    padding: 4
                    implicitHeight: Math.min(popupColumn.implicitHeight + 8, 320)

                    background: Rectangle {
                        color: Theme.bgElevated
                        radius: Theme.radiusSm
                        border.width: 1
                        border.color: Theme.borderStrong
                    }

                    contentItem: Flickable {
                        clip: true
                        contentHeight: popupColumn.implicitHeight

                        Column {
                            id: popupColumn
                            width: parent.width
                            spacing: 2

                            CategoryDropdownRow {
                                width: popupColumn.width
                                label: "Tüm Kategoriler"
                                isSelected: root.selectedCategoryId === 0
                                onClicked: {
                                    root.selectedCategoryId = 0
                                    root.updateFilters()
                                    categoryPopup.visible = false
                                }
                            }

                            Repeater {
                                model: bridge.settings.categories
                                CategoryDropdownRow {
                                    width: popupColumn.width
                                    label: modelData.name
                                    dotColor: modelData.color_hex || Theme.fallbackCategoryColor
                                    count: modelData.resource_count
                                    isSelected: root.selectedCategoryId === modelData.id
                                    onClicked: {
                                        root.selectedCategoryId = modelData.id
                                        root.updateFilters()
                                        categoryPopup.visible = false
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: Theme.borderSubtle
            }
        }

        // 2. Kart Grid Alanı (Showcase)
        Item {
            width: parent.width
            height: parent.height - 64

            // Boş Durum
            Column {
                anchors.centerIn: parent
                spacing: 12
                visible: bridge.library.resourcesModel.count === 0

                Rectangle {
                    width: 64
                    height: 64
                    radius: Theme.radiusMd
                    color: Theme.bgElevated
                    border.width: 1
                    border.color: Theme.borderSubtle
                    anchors.horizontalCenter: parent.horizontalCenter

                    AppIcon {
                        anchors.centerIn: parent
                        name: "fa5s.bookmark"
                        size: 26
                        color: Theme.textMuted
                    }
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: bridge.workspace.isAcademic ? "Henüz makale veya PDF yok" : "Henüz kriterlere uygun kaynak yok"
                    font.family: Theme.fontHeading
                    font.pixelSize: Theme.fontMd
                    font.weight: Font.DemiBold
                    color: Theme.textPrimary
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: bridge.workspace.isAcademic ? "Yeni bir PDF, DOI/arXiv kimliği ya da Makale Market sonucu ekleyin." : "Yeni bir web bağlantısı veya not ekleyerek başlayın."
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textMuted
                }

                AppButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: bridge.workspace.isAcademic ? "İlk Makaleyi Ekle" : "İlk Kaynağı Ekle"
                    iconName: "fa5s.plus"
                    variant: "subtle"
                    onClicked: root.newResourceRequested()
                }
            }

            // Kartlar GridView
            GridView {
                id: grid
                anchors.fill: parent
                anchors.margins: 24
                visible: bridge.library.resourcesModel.count > 0
                clip: true

                // Esnek hücre: sütun sayısı en az 290 px'lik hücreye göre seçilir, kalan genişlik kartlara dağıtılır
                // (sağda boşluk kalmaz); kartlar 274 px ile ~360 px arasında esner.
                readonly property int minCellWidth: 290
                readonly property int columns: Math.max(1, Math.floor(width / minCellWidth))
                cellWidth: Math.floor(width / columns)
                cellHeight: bridge.isSimpleMode ? 148 : 305
                model: bridge.library.resourcesModel

                delegate: AppCard {
                    isSimple: bridge.isSimpleMode
                    cardWidth: grid.cellWidth - 16
                    cardHeight: bridge.isSimpleMode ? 136 : 290
                    onClicked: {
                        bridge.library.selectResource(model.id)
                        root.cardSelected(model.id)
                    }
                    onOpenRequested: bridge.reader.openReader(model.id)
                    onPinToggled: bridge.library.togglePin(model.id)
                    onFavoriteToggled: bridge.library.toggleFavorite(model.id)
                }

                ScrollBar.vertical: ScrollBar {
                    active: true
                }
            }
        }
    }
}
