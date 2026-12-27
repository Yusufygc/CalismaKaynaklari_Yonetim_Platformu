import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme"

Item {
    id: root

    property string searchQuery: ""
    property int selectedCategoryId: 0
    property string selectedStatus: "ALL"
    property bool favoriteOnly: false
    readonly property bool hasActiveFilters: searchQuery !== "" || selectedCategoryId !== 0 || selectedStatus !== "ALL" || favoriteOnly
    readonly property int topBarHeight: 64
    property real rightInset: 0
    property var selectedIds: ({})
    readonly property int selectionCount: Object.keys(selectedIds).length
    property var pendingDeleteIds: []
    property string pendingDeleteTitle: ""

    signal newResourceRequested()
    signal cardSelected(int resourceId)
    signal filtersCleared()

    function toggleSelection(resourceId) {
        const next = Object.assign({}, root.selectedIds)
        if (next[resourceId]) delete next[resourceId]
        else next[resourceId] = true
        root.selectedIds = next
        if (Object.keys(next).length > 0)
            bridge.library.closeDrawer()
    }

    function clearSelection() {
        if (root.selectionCount > 0)
            root.selectedIds = ({})
    }

    function askDeleteSingle(resourceId, title) {
        root.pendingDeleteIds = [resourceId]
        root.pendingDeleteTitle = title || ""
        deleteConfirmDialog.open()
    }

    function askDeleteSelected() {
        const ids = Object.keys(root.selectedIds).map(Number).filter(id => id > 0)
        if (!ids.length) return
        root.pendingDeleteIds = ids
        root.pendingDeleteTitle = ""
        deleteConfirmDialog.open()
    }

    onVisibleChanged: if (!visible) clearSelection()

    Connections {
        target: bridge.workspace
        function onChanged() { root.clearSelection() }
    }

    Shortcut {
        sequence: StandardKey.Delete
        enabled: root.visible && root.selectionCount > 0 && !searchBar.inputFocused && !deleteConfirmDialog.opened
        onActivated: root.askDeleteSelected()
    }

    ConfirmDialog {
        id: deleteConfirmDialog
        objectName: "showcaseDeleteConfirm"
        title: root.pendingDeleteIds.length > 1 ? "Seçilen Kaynakları Sil" : "Kaynağı Sil"
        message: root.pendingDeleteIds.length > 1
                 ? (root.pendingDeleteIds.length + " kaynak kalıcı olarak silinecek. Bu işlem geri alınamaz.")
                 : ("\"" + root.pendingDeleteTitle + "\" kalıcı olarak silinecek. Bu işlem geri alınamaz.")
        onConfirmed: {
            const ids = root.pendingDeleteIds
            root.pendingDeleteIds = []
            root.clearSelection()
            if (ids.length === 1) bridge.library.deleteResource(ids[0])
            else if (ids.length > 1) bridge.library.deleteResource(ids)
        }
    }

    Popup {
        id: cardContextMenu
        objectName: "cardContextMenu"
        property var ctxResource: null
        readonly property bool isBulkSelected: Boolean(ctxResource && root.selectionCount > 1 && root.selectedIds[ctxResource.id] === true)

        width: 214
        padding: 4
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            color: Theme.popoverBg
            radius: Theme.radiusSm
            border.width: 1
            border.color: Theme.borderStrong
        }

        function openForCard(cardData, px, py) {
            ctxResource = {
                id: cardData.id,
                title: cardData.title || "",
                isPinned: Boolean(cardData.isPinned),
                isFavorite: Boolean(cardData.isFavorite),
                isVideo: Boolean(cardData.isVideo)
            }
            const menuH = contentItem.implicitHeight + 8
            x = Math.max(8, Math.min(root.width - width - 8, px))
            y = Math.max(8, Math.min(root.height - menuH - 8, py))
            open()
        }

        contentItem: Column {
            width: cardContextMenu.width - 8
            spacing: 2

            AppButton {
                objectName: "contextDeleteSelectedAction"
                visible: cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: "Seçilenleri Sil (" + root.selectionCount + ")"
                iconName: "fa5s.trash"
                iconSize: 12
                variant: "danger"
                onClicked: {
                    cardContextMenu.close()
                    root.askDeleteSelected()
                }
            }

            AppButton {
                visible: cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: "Seçimi Temizle"
                iconName: "fa5s.times"
                iconSize: 12
                variant: "ghost"
                onClicked: {
                    cardContextMenu.close()
                    root.clearSelection()
                }
            }

            AppButton {
                visible: !cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: "Aç"
                iconName: (cardContextMenu.ctxResource && cardContextMenu.ctxResource.isVideo) ? "fa5s.play" : "fa5s.book-open"
                iconSize: 12
                variant: "ghost"
                onClicked: {
                    const id = cardContextMenu.ctxResource ? cardContextMenu.ctxResource.id : 0
                    cardContextMenu.close()
                    if (id > 0) bridge.reader.openReader(id)
                }
            }

            AppButton {
                visible: !cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: (cardContextMenu.ctxResource && cardContextMenu.ctxResource.isPinned) ? "Sabitlemeyi Kaldır" : "Sabitle"
                iconName: "fa5s.thumbtack"
                iconSize: 12
                variant: "ghost"
                onClicked: {
                    const id = cardContextMenu.ctxResource ? cardContextMenu.ctxResource.id : 0
                    cardContextMenu.close()
                    if (id > 0) bridge.library.togglePin(id)
                }
            }

            AppButton {
                visible: !cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: (cardContextMenu.ctxResource && cardContextMenu.ctxResource.isFavorite) ? "Favorilerden Çıkar" : "Favorilere Ekle"
                iconName: "fa5s.heart"
                iconSize: 12
                variant: "ghost"
                onClicked: {
                    const id = cardContextMenu.ctxResource ? cardContextMenu.ctxResource.id : 0
                    cardContextMenu.close()
                    if (id > 0) bridge.library.toggleFavorite(id)
                }
            }

            AppButton {
                visible: !cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: (cardContextMenu.ctxResource && root.selectedIds[cardContextMenu.ctxResource.id] === true) ? "Seçimi Kaldır" : "Seç (Ctrl+Tık)"
                iconName: "fa5s.check-square"
                iconSize: 12
                variant: "ghost"
                onClicked: {
                    const id = cardContextMenu.ctxResource ? cardContextMenu.ctxResource.id : 0
                    cardContextMenu.close()
                    if (id > 0) root.toggleSelection(id)
                }
            }

            Rectangle {
                visible: !cardContextMenu.isBulkSelected
                width: parent.width - 8
                anchors.horizontalCenter: parent.horizontalCenter
                height: 1
                color: Theme.borderSubtle
            }

            AppButton {
                objectName: "contextDeleteAction"
                visible: !cardContextMenu.isBulkSelected
                width: parent.width
                implicitHeight: 32
                text: "Sil"
                iconName: "fa5s.trash"
                iconSize: 12
                variant: "danger"
                onClicked: {
                    const res = cardContextMenu.ctxResource
                    cardContextMenu.close()
                    if (res && res.id > 0) root.askDeleteSingle(res.id, res.title)
                }
            }
        }
    }

    function clearAllFilters() {
        searchDebounce.stop()
        searchBar.text = ""
        searchQuery = ""
        selectedCategoryId = 0
        selectedStatus = "ALL"
        favoriteOnly = false
        updateFilters()
        filtersCleared()
    }

    function updateFilters() {
        clearSelection()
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
                width: Math.max(160, Math.min(340, rightActionsRow.x - 24 - 6 - 32 - 12 - 110 - 24))
                placeholder: "Başlık, not veya URL ara..."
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
                                    count: (bridge.library.stats.category_counts && bridge.library.stats.category_counts[String(modelData.id)]) || 0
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
                anchors.horizontalCenterOffset: -root.rightInset / 2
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
                    text: root.hasActiveFilters
                          ? "Eşleşen kaynak bulunamadı"
                          : (bridge.workspace.isAcademic ? "Henüz makale veya PDF yok" : "Henüz kriterlere uygun kaynak yok")
                    font.family: Theme.fontHeading
                    font.pixelSize: Theme.fontMd
                    font.weight: Font.DemiBold
                    color: Theme.textPrimary
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: root.hasActiveFilters
                          ? "Arama veya filtre ölçütlerini değiştirip tekrar dene."
                          : (bridge.workspace.isAcademic ? "Yeni bir PDF, DOI/arXiv kimliği ya da Makale Market sonucu ekle." : "Yeni bir web bağlantısı veya not ekleyerek başla.")
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textMuted
                }

                AppButton {
                    objectName: root.hasActiveFilters ? "clearFiltersButton" : "emptyAddButton"
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: root.hasActiveFilters
                          ? "Filtreleri Temizle"
                          : (bridge.workspace.isAcademic ? "İlk Makaleyi Ekle" : "İlk Kaynağı Ekle")
                    iconName: root.hasActiveFilters ? "fa5s.times" : "fa5s.plus"
                    variant: "subtle"
                    onClicked: root.hasActiveFilters ? root.clearAllFilters() : root.newResourceRequested()
                }
            }

            // Kartlar GridView
            GridView {
                id: grid
                anchors.fill: parent
                anchors.margins: 24
                anchors.rightMargin: 24 + root.rightInset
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
                    id: cardDelegate
                    isSimple: bridge.isSimpleMode
                    isSelected: root.selectedIds[model.id] === true
                    cardWidth: grid.cellWidth - 16
                    cardHeight: bridge.isSimpleMode ? 136 : 290
                    onClicked: {
                        if (root.selectionCount > 0) root.clearSelection()
                        bridge.library.selectResource(model.id)
                        root.cardSelected(model.id)
                    }
                    onCtrlClicked: root.toggleSelection(model.id)
                    onContextMenuRequested: function(mx, my) {
                        const pt = cardDelegate.mapToItem(root, mx, my)
                        cardContextMenu.openForCard(model, pt.x, pt.y)
                    }
                    onOpenRequested: bridge.reader.openReader(model.id)
                    onPinToggled: bridge.library.togglePin(model.id)
                    onFavoriteToggled: bridge.library.toggleFavorite(model.id)
                }

                ScrollBar.vertical: ScrollBar {
                    active: true
                }
            }

            // Yüzen çoklu seçim çubuğu (Ctrl+Tık)
            Rectangle {
                id: selectionBar
                objectName: "showcaseSelectionBar"
                visible: root.selectionCount > 0
                z: 50
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 20
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.horizontalCenterOffset: -root.rightInset / 2
                implicitWidth: selectionBarRow.implicitWidth + 24
                height: 44
                radius: Theme.radiusPill
                color: Theme.popoverBg
                border.width: 1
                border.color: Theme.accent

                Row {
                    id: selectionBarRow
                    anchors.centerIn: parent
                    spacing: 10

                    Text {
                        objectName: "showcaseSelectionCount"
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.selectionCount + " kaynak seçili"
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSm
                        font.weight: Font.DemiBold
                        color: Theme.textPrimary
                    }

                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 1
                        height: 20
                        color: Theme.borderSubtle
                    }

                    AppButton {
                        objectName: "clearSelectionButton"
                        anchors.verticalCenter: parent.verticalCenter
                        implicitHeight: 30
                        text: "Seçimi Temizle"
                        variant: "ghost"
                        onClicked: root.clearSelection()
                    }

                    AppButton {
                        objectName: "deleteSelectedButton"
                        anchors.verticalCenter: parent.verticalCenter
                        implicitHeight: 30
                        text: "Seçilenleri Sil (" + root.selectionCount + ")"
                        iconName: "fa5s.trash"
                        iconSize: 12
                        variant: "danger"
                        onClicked: root.askDeleteSelected()
                    }
                }
            }
        }
    }
}
