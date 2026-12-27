import QtQuick
import QtQuick.Controls
import "../components"
import "../theme"

// PDF.js okuyucu yan paneli: Sayfalar, Anahat, Notlarım (panel ici aramali), Kelimeler, Kaynakça.
Rectangle {
    id: root

    property var resource: ({})
    property int documentId: 0
    property int pageCount: 0
    property int currentPage: 0

    signal pageRequested(int page, point location)
    signal relinkRequested(int annotationId, string quote)

    color: Theme.bgSidebar
    property int activeTab: 2 // 0: Sayfalar, 1: Anahat, 2: Notlarım, 3: Kelimeler, 4: Kaynakça
    property string labelFilter: ""
    property string tagFilter: ""
    property bool orphanFilter: false
    property string noteSearch: ""
    property string relatedKind: "references"

    readonly property string paperOpenAlexId: (resource && resource.paper) ? resource.paper.openalexId : ""
    readonly property string pdfUrl: (resource && resource.pdfFileUrl) ? resource.pdfFileUrl : ""
    readonly property bool outlineLoaded: pdfUrl !== "" && bridge.reader.pdfOutlines[pdfUrl] !== undefined
    readonly property var outlineItems: outlineLoaded ? bridge.reader.pdfOutlines[pdfUrl] : []

    function filteredNotebook() {
        const raw = bridge.pdf.notebookItems(root.labelFilter, root.tagFilter, root.orphanFilter, bridge.pdf.revision)
        const q = root.noteSearch.trim().toLowerCase()
        if (!q) return raw
        return raw.filter(item => (item.text || "").toLowerCase().includes(q) || (item.comment || "").toLowerCase().includes(q))
    }

    function ensureRelatedLoaded() {
        if (activeTab !== 4 || !resource || !resource.id || paperOpenAlexId === "")
            return
        if (bridge.citations.relatedPapers.openalexId !== paperOpenAlexId)
            bridge.citations.loadRelatedPapers(resource.id)
    }

    function ensureOutlineLoaded() {
        if (activeTab === 1 && pdfUrl !== "")
            bridge.reader.loadPdfOutline(pdfUrl)
    }

    onActiveTabChanged: { ensureRelatedLoaded(); ensureOutlineLoaded() }
    onResourceChanged: { ensureRelatedLoaded(); ensureOutlineLoaded() }

    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.borderSubtle }

    Column {
        anchors.fill: parent
        anchors.rightMargin: 1
        spacing: 0

        Row {
            id: tabRow
            width: parent.width
            height: 38
            padding: 4
            spacing: 2

            Repeater {
                model: ["Sayfa", "Anahat", "Notlar", "Kelime", "Atıf"]
                delegate: Rectangle {
                    required property string modelData
                    required property int index
                    width: (tabRow.width - 8 - 8) / 5
                    height: 28
                    radius: Theme.radiusXs
                    color: root.activeTab === index ? Theme.accentSubtle : "transparent"
                    border.width: root.activeTab === index ? 1 : 0
                    border.color: Theme.accent

                    Text {
                        anchors.centerIn: parent
                        text: parent.modelData
                        font.family: Theme.fontFamily
                        font.pixelSize: 10
                        font.weight: root.activeTab === parent.index ? Font.DemiBold : Font.Normal
                        color: root.activeTab === parent.index ? Theme.accentText : Theme.textSecondary
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.activeTab = parent.index
                    }
                }
            }
        }

        Rectangle { width: parent.width; height: 1; color: Theme.borderSubtle }

        Item {
            width: parent.width
            height: parent.height - tabRow.height - 1

            // --- 0: Sayfalar (pypdfium2 image://pdfthumb) ---
            ListView {
                id: thumbList
                anchors.fill: parent
                visible: root.activeTab === 0
                clip: true
                spacing: 10
                topMargin: 10
                bottomMargin: 10
                model: root.documentId > 0 ? root.pageCount : 0
                currentIndex: root.currentPage
                ScrollBar.vertical: ScrollBar {}

                delegate: Item {
                    id: thumbDelegate
                    required property int index
                    width: thumbList.width
                    height: 186

                    Rectangle {
                        id: thumbFrame
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 124
                        height: 162
                        color: "white"
                        border.width: thumbDelegate.index === root.currentPage ? 2 : 1
                        border.color: thumbDelegate.index === root.currentPage ? Theme.accent : Theme.borderStrong

                        Image {
                            anchors.fill: parent
                            anchors.margins: 2
                            asynchronous: true
                            fillMode: Image.PreserveAspectFit
                            source: (root.activeTab === 0 && root.documentId > 0) ? ("image://pdfthumb/" + root.documentId + "/" + thumbDelegate.index) : ""
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.pageRequested(thumbDelegate.index, Qt.point(-1, -1))
                        }
                    }

                    Text {
                        anchors.top: thumbFrame.bottom
                        anchors.topMargin: 2
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: thumbDelegate.index + 1
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: thumbDelegate.index === root.currentPage ? Theme.accentText : Theme.textMuted
                    }
                }
            }

            // --- 1: Anahat ---
            Item {
                anchors.fill: parent
                visible: root.activeTab === 1

                ListView {
                    id: outlineList
                    anchors.fill: parent
                    clip: true
                    model: root.outlineItems
                    ScrollBar.vertical: ScrollBar {}

                    delegate: Rectangle {
                        id: outlineItem
                        required property var modelData
                        width: outlineList.width
                        height: 30
                        color: outlineMouse.containsMouse ? Theme.bgHover : "transparent"

                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 10 + outlineItem.modelData.level * 12
                            anchors.right: parent.right
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            text: outlineItem.modelData.title
                            elide: Text.ElideRight
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontXs
                            font.weight: outlineItem.modelData.level === 0 ? Font.DemiBold : Font.Normal
                            color: Theme.textPrimary
                        }

                        MouseArea {
                            id: outlineMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.pageRequested(outlineItem.modelData.page, Qt.point(-1, -1))
                        }
                    }
                }

                Text {
                    anchors.centerIn: parent
                    width: parent.width - 28
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    visible: outlineList.count === 0
                    text: root.outlineLoaded ? "Bu PDF'te anahat (içindekiler) bilgisi yok." : "Anahat yükleniyor..."
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textMuted
                }
            }

            // --- 2: Notlarım (panel ici arama + suzgecler + hizli silme) ---
            Item {
                anchors.fill: parent
                visible: root.activeTab === 2

                Rectangle {
                    id: noteSearchBox
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: 8
                    height: 28
                    radius: Theme.radiusXs
                    color: Theme.bgSurface
                    border.width: 1
                    border.color: noteSearchInput.activeFocus ? Theme.borderFocus : Theme.borderSubtle

                    TextInput {
                        id: noteSearchInput
                        objectName: "noteSearchInput"
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 8
                        verticalAlignment: TextInput.AlignVCenter
                        color: Theme.textPrimary
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        onTextChanged: root.noteSearch = text
                        clip: true

                        Text {
                            anchors.fill: parent
                            verticalAlignment: Text.AlignVCenter
                            text: "Notlarda ara..."
                            font: noteSearchInput.font
                            color: Theme.textMuted
                            visible: !noteSearchInput.text
                        }
                    }
                }

                Column {
                    id: chipRows
                    anchors.top: noteSearchBox.bottom
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.topMargin: 8
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    spacing: 5

                    Flickable {
                        width: parent.width
                        height: labelChips.implicitHeight
                        contentWidth: labelChips.implicitWidth
                        contentHeight: height
                        flickableDirection: Flickable.HorizontalFlick
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds

                        Row {
                            id: labelChips
                            spacing: 5

                            AppFilterChip {
                                text: "Tümü"
                                isSelected: root.labelFilter === ""
                                onClicked: root.labelFilter = ""
                            }

                            Repeater {
                                model: bridge.pdf.labels
                                AppFilterChip {
                                    required property var modelData
                                    text: modelData.name
                                    dotColor: modelData.color
                                    isSelected: root.labelFilter === modelData.key
                                    onClicked: root.labelFilter = (root.labelFilter === modelData.key ? "" : modelData.key)
                                }
                            }
                        }
                    }

                    Flickable {
                        width: parent.width
                        height: tagChips.implicitHeight
                        visible: bridge.pdf.orphanCount > 0 || bridge.pdf.tags.length > 0
                        contentWidth: tagChips.implicitWidth
                        contentHeight: height
                        flickableDirection: Flickable.HorizontalFlick
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds

                        Row {
                            id: tagChips
                            spacing: 5

                            AppFilterChip {
                                objectName: "orphanFilterChip"
                                visible: bridge.pdf.orphanCount > 0
                                text: "Yetim (" + bridge.pdf.orphanCount + ")"
                                dotColor: Theme.danger
                                isSelected: root.orphanFilter
                                onClicked: root.orphanFilter = !root.orphanFilter
                            }

                            Repeater {
                                model: bridge.pdf.tags
                                AppFilterChip {
                                    required property var modelData
                                    objectName: "tagFilterChip"
                                    text: "#" + modelData.name + " (" + modelData.count + ")"
                                    isSelected: root.tagFilter === modelData.name
                                    onClicked: root.tagFilter = (root.tagFilter === modelData.name ? "" : modelData.name)
                                }
                            }
                        }
                    }
                }

                ListView {
                    id: notesList
                    anchors.top: chipRows.bottom
                    anchors.topMargin: 8
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    clip: true
                    spacing: 6
                    ScrollBar.vertical: ScrollBar {}
                    model: root.activeTab === 2 ? root.filteredNotebook() : []

                    delegate: Rectangle {
                        id: noteItem
                        required property var modelData
                        readonly property bool isOrphan: modelData.kind === "highlight" && modelData.status === "orphaned"
                        width: notesList.width - 16
                        x: 8
                        implicitHeight: noteCol.implicitHeight + 14
                        radius: Theme.radiusSm
                        color: noteMouse.containsMouse ? Theme.bgHover : Theme.bgElevated
                        border.width: 1
                        border.color: Theme.borderSubtle

                        Rectangle {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: 3
                            color: noteItem.modelData.color !== "" ? noteItem.modelData.color : Theme.accent
                        }

                        Column {
                            id: noteCol
                            anchors.fill: parent
                            anchors.margins: 8
                            anchors.leftMargin: 12
                            spacing: 3

                            Row {
                                width: parent.width
                                Text {
                                    width: parent.width - 20
                                    text: noteItem.modelData.label + " · s. " + (noteItem.modelData.page + 1)
                                    font.family: Theme.fontFamily
                                    font.pixelSize: 10
                                    font.weight: Font.Bold
                                    color: Theme.textMuted
                                }
                                AppIconButton {
                                    iconName: "fa5s.trash"
                                    iconSize: 9
                                    implicitWidth: 18
                                    implicitHeight: 18
                                    tooltip: "Sil"
                                    onClicked: {
                                        if (noteItem.modelData.kind === "note")
                                            bridge.pdf.deleteNote(noteItem.modelData.id)
                                        else
                                            bridge.pdf.deleteAnnotation(noteItem.modelData.id)
                                    }
                                }
                            }
                            Text {
                                width: parent.width
                                text: noteItem.modelData.text
                                maximumLineCount: 3
                                wrapMode: Text.Wrap
                                elide: Text.ElideRight
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontXs
                                color: Theme.textPrimary
                            }
                            Text {
                                width: parent.width
                                visible: noteItem.modelData.comment !== ""
                                text: "Yorum: " + noteItem.modelData.comment
                                wrapMode: Text.Wrap
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontXs
                                font.italic: true
                                color: Theme.accentText
                            }
                            AppButton {
                                objectName: "relinkButton"
                                visible: noteItem.isOrphan
                                text: "Yeniden bağla"
                                variant: "ghost"
                                implicitHeight: 22
                                onClicked: root.relinkRequested(noteItem.modelData.id, noteItem.modelData.text)
                            }
                        }

                        MouseArea {
                            id: noteMouse
                            anchors.fill: parent
                            z: -1
                            hoverEnabled: true
                            cursorShape: noteItem.isOrphan ? Qt.ArrowCursor : Qt.PointingHandCursor
                            enabled: !noteItem.isOrphan
                            onClicked: root.pageRequested(noteItem.modelData.page, Qt.point(-1, -1))
                        }
                    }
                }

                Text {
                    anchors.centerIn: notesList
                    width: parent.width - 28
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    visible: notesList.count === 0
                    text: "Henüz alıntı veya not yok."
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSm
                    color: Theme.textMuted
                }
            }

            // --- 3: Kelimeler ---
            Item {
                anchors.fill: parent
                visible: root.activeTab === 3
                ListView {
                    id: termList
                    anchors.fill: parent
                    clip: true
                    spacing: 6
                    topMargin: 8
                    ScrollBar.vertical: ScrollBar {}
                    model: root.activeTab === 3 ? bridge.pdf.terms : []
                    delegate: Rectangle {
                        required property var modelData
                        width: termList.width - 16
                        x: 8
                        implicitHeight: termCol.implicitHeight + 14
                        radius: Theme.radiusSm
                        color: Theme.bgElevated
                        border.width: 1
                        border.color: Theme.borderSubtle
                        Column {
                            id: termCol
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 2
                            Row {
                                width: parent.width
                                Text { width: parent.width - 20; text: modelData.word + " — " + modelData.translation; wrapMode: Text.Wrap; font.family: Theme.fontFamily; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; color: Theme.textPrimary }
                                AppIconButton { iconName: "fa5s.trash"; iconSize: 9; implicitWidth: 18; implicitHeight: 18; tooltip: "Sil"; onClicked: bridge.pdf.deleteTerm(modelData.id) }
                            }
                            Text { width: parent.width; visible: modelData.context !== ""; text: modelData.context; maximumLineCount: 2; elide: Text.ElideRight; wrapMode: Text.Wrap; font.family: Theme.fontFamily; font.pixelSize: 10; color: Theme.textMuted }
                        }
                        MouseArea { anchors.fill: parent; z: -1; cursorShape: modelData.page >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor; enabled: modelData.page >= 0; onClicked: root.pageRequested(modelData.page, Qt.point(-1, -1)) }
                    }
                }
                Text { anchors.centerIn: parent; width: parent.width - 28; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; visible: termList.count === 0; text: "Henüz kelime yok. Metin seçip «Kelime» ile ekleyebilirsin."; font.family: Theme.fontFamily; font.pixelSize: Theme.fontSm; color: Theme.textMuted }
            }

            // --- 4: Kaynakça (OpenAlex) ---
            PdfRelatedTab {
                anchors.fill: parent
                visible: root.activeTab === 4
                resource: root.resource
                relatedKind: root.relatedKind
            }
        }
    }
}
