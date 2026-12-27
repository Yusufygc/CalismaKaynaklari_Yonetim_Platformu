import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import "../theme"

Rectangle {
    id: root

    property var resource: bridge.library.selectedResource
    property bool isOpen: bridge.library.isDrawerOpen
    property int drawerWidth: 380
    property bool confirmDelete: false
    readonly property var paperMeta: (root.resource && root.resource.paper) ? root.resource.paper : null
    readonly property bool hasPaperMeta: Boolean(paperMeta && ((paperMeta.authors && paperMeta.authors.length > 0) || paperMeta.year || paperMeta.venue || paperMeta.doi))
    readonly property string paperSummaryLine: {
        if (!paperMeta) return ""
        const parts = []
        if (paperMeta.authors && paperMeta.authors.length > 0) {
            const shown = paperMeta.authors.slice(0, 3).join(", ")
            parts.push(paperMeta.authors.length > 3 ? shown + " vd." : shown)
        }
        if (paperMeta.year) parts.push(String(paperMeta.year))
        if (paperMeta.venue) parts.push(paperMeta.venue)
        if (paperMeta.citationCount > 0) parts.push(paperMeta.citationCount + " atıf")
        return parts.join(" · ")
    }

    signal editRequested(var res)

    // Bekleyen "Emin misin?" yalnız onu isteyen kaynak için ve kısa süre geçerli; yoksa tek tık başka kaynağı siler.
    onResourceChanged: confirmDelete = false
    Timer {
        running: root.confirmDelete
        interval: 4000
        onTriggered: root.confirmDelete = false
    }

    width: drawerWidth
    height: parent.height
    property real reveal: isOpen ? 1 : 0
    visible: reveal > 0
    x: parent.width - width * reveal
    color: Theme.bgSidebar
    clip: true

    Behavior on reveal { NumberAnimation { duration: Theme.animBase; easing.type: Easing.OutCubic } }

    // Sol kenar: sol kenar çubuğuyla simetrik 1px ayraç
    Rectangle {
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 1
        color: Theme.borderSubtle
        z: 2
    }

    // PDF'i olmayan kaynaklarda mevcut kayda PDF bağla (kopya kaynak oluşturmaz)
    FileDialog {
        id: attachPdfDialog
        title: "Bu Kaynağa PDF Bağla"
        fileMode: FileDialog.OpenFile
        nameFilters: ["PDF dosyaları (*.pdf)"]
        onAccepted: if (root.resource) bridge.library.intake.attachPdf(root.resource.id, selectedFile)
    }

    // 1. Sabit Üst Bar
    InspectorTopBar {
        id: topBar
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: 1
        resource: root.resource
        onCloseRequested: root.confirmDelete = false
    }

    // 2. Kaydırılabilir İçerik
    Flickable {
        anchors.top: topBar.bottom
        anchors.bottom: footerBar.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: 1
        contentHeight: contentCol.implicitHeight + 24
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        Column {
            id: contentCol
            width: parent.width
            padding: 20
            spacing: 16

            // Başlık + Meta satırı
            Column {
                width: parent.width - 40
                spacing: 8

                Text {
                    width: parent.width
                    text: root.resource && root.resource.title ? root.resource.title : "İsimsiz Kaynak"
                    font.family: Theme.fontHeading
                    font.pixelSize: Theme.fontLg
                    font.weight: Font.Bold
                    lineHeight: 1.25
                    color: Theme.textPrimary
                    wrapMode: Text.Wrap
                }

                Row {
                    spacing: 8
                    width: parent.width

                    AppBadge {
                        visible: Boolean(root.resource && root.resource.categoryName)
                        text: (root.resource && root.resource.categoryName) || ""
                        dotColor: (root.resource && root.resource.categoryColor) || "transparent"
                        badgeColor: Theme.bgSurface
                        borderColor: Theme.borderSubtle
                        textColor: Theme.textPrimary
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: Boolean(root.resource && (root.resource.readingMinutes > 0 || root.resource.createdAt))
                        text: {
                            const parts = []
                            if (root.resource && root.resource.readingMinutes > 0)
                                parts.push(root.resource.readingMinutes + " dk okuma")
                            if (root.resource && root.resource.createdAt)
                                parts.push(root.resource.createdAt)
                            return parts.join(" · ")
                        }
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontXs
                        color: Theme.textMuted
                        elide: Text.ElideRight
                    }
                }

                // Akademik Künye Özeti (varsa)
                Rectangle {
                    objectName: "inspectorPaperMeta"
                    visible: root.hasPaperMeta
                    width: parent.width
                    implicitHeight: metaCol.implicitHeight + 16
                    radius: Theme.radiusSm
                    color: Theme.bgSurface
                    border.width: 1
                    border.color: Theme.borderSubtle

                    Column {
                        id: metaCol
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 6

                        Text {
                            width: parent.width
                            visible: root.paperSummaryLine !== ""
                            text: root.paperSummaryLine
                            wrapMode: Text.Wrap
                            lineHeight: 1.25
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontXs
                            color: Theme.textSecondary
                        }

                        Row {
                            width: parent.width
                            spacing: 8

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                visible: Boolean(root.paperMeta && root.paperMeta.doi)
                                width: Math.max(0, parent.width - copyApaBtn.width - 8)
                                text: (root.paperMeta && root.paperMeta.doi) ? ("DOI: " + root.paperMeta.doi) : ""
                                elide: Text.ElideRight
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontXs
                                color: Theme.textMuted
                            }

                            AppButton {
                                id: copyApaBtn
                                objectName: "drawerCopyApaButton"
                                anchors.verticalCenter: parent.verticalCenter
                                text: "APA Kopyala"
                                iconName: "fa5s.copy"
                                iconSize: 11
                                variant: "ghost"
                                implicitHeight: 24
                                onClicked: if (root.resource) bridge.citations.copyCitation(root.resource.id, "apa")
                            }
                        }
                    }
                }
            }

            // Aksiyon Bloğu: tek ana CTA + tek kompakt yardımcı satır
            Column {
                width: parent.width - 40
                spacing: 8

                AppButton {
                    objectName: "openReaderButton"
                    width: parent.width
                    implicitHeight: 36
                    text: (root.resource && root.resource.isVideo) ? "Videoyu Aç" : ((root.resource && root.resource.pdfFileUrl) ? "PDF'i Aç" : "Okuyucuda Aç")
                    iconName: (root.resource && root.resource.isVideo) ? "fa5s.play" : "fa5s.book-open"
                    variant: "primary"
                    onClicked: if (root.resource) bridge.reader.openReader(root.resource.id)
                }

                Row {
                    id: secondaryActionsRow
                    visible: Boolean(root.resource && root.resource.id)
                    width: parent.width
                    spacing: 8

                    AppButton {
                        id: attachPdfBtn
                        objectName: "drawerAttachPdfButton"
                        visible: Boolean(root.resource && root.resource.id && !root.resource.pdfFileUrl && !root.resource.isVideo)
                        width: 128
                        implicitHeight: 32
                        text: "PDF Bağla"
                        iconName: "fa5s.paperclip"
                        iconSize: 12
                        variant: "secondary"
                        onClicked: attachPdfDialog.open()
                    }

                    AppButton {
                        objectName: "moveWorkspaceButton"
                        width: attachPdfBtn.visible ? (secondaryActionsRow.width - attachPdfBtn.width - secondaryActionsRow.spacing) : secondaryActionsRow.width
                        implicitHeight: 32
                        text: (root.resource && root.resource.workspace === "academic") ? "Genel Alana Taşı" : "Akademik Alana Taşı"
                        iconName: (root.resource && root.resource.workspace === "academic") ? "fa5s.globe" : "fa5s.graduation-cap"
                        iconSize: 12
                        variant: "secondary"
                        onClicked: if (root.resource) bridge.workspace.moveResource(root.resource.id, root.resource.workspace === "academic" ? "general" : "academic")
                    }
                }
            }

            // Tek Parça 4'lü Durum Kontrolü (Segmented)
            Column {
                width: parent.width - 40
                spacing: 6

                Text {
                    text: "DURUM"
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    font.letterSpacing: 0.6
                    color: Theme.textMuted
                }

                Rectangle {
                    width: parent.width
                    height: 34
                    radius: Theme.radiusSm
                    color: Theme.bgSurface
                    border.width: 1
                    border.color: Theme.borderSubtle

                    Row {
                        anchors.fill: parent
                        anchors.margins: 3
                        spacing: 3

                        StatusPill {
                            width: (parent.width - 9) / 4
                            height: parent.height
                            text: "Gelen"
                            statusKey: "INBOX"
                            dotColor: Theme.statusInbox
                            isSelected: root.resource && root.resource.status === "INBOX"
                            onClicked: bridge.library.updateResourceStatus(root.resource.id, "INBOX")
                        }

                        StatusPill {
                            width: (parent.width - 9) / 4
                            height: parent.height
                            text: "Planlandı"
                            statusKey: "PLANNED"
                            dotColor: Theme.statusPlanned
                            isSelected: root.resource && root.resource.status === "PLANNED"
                            onClicked: bridge.library.updateResourceStatus(root.resource.id, "PLANNED")
                        }

                        StatusPill {
                            width: (parent.width - 9) / 4
                            height: parent.height
                            text: "Devam"
                            statusKey: "IN_PROGRESS"
                            dotColor: Theme.statusInProgress
                            isSelected: root.resource && root.resource.status === "IN_PROGRESS"
                            onClicked: bridge.library.updateResourceStatus(root.resource.id, "IN_PROGRESS")
                        }

                        StatusPill {
                            width: (parent.width - 9) / 4
                            height: parent.height
                            text: "Bitti"
                            statusKey: "COMPLETED"
                            dotColor: Theme.statusCompleted
                            isSelected: root.resource && root.resource.status === "COMPLETED"
                            onClicked: bridge.library.updateResourceStatus(root.resource.id, "COMPLETED")
                        }
                    }
                }
            }

            // Etiketler
            Column {
                visible: Boolean(root.resource && root.resource.tags && root.resource.tags.length > 0)
                spacing: 6
                width: parent.width - 40

                Text {
                    text: "ETİKETLER"
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    font.letterSpacing: 0.6
                    color: Theme.textMuted
                }

                Flow {
                    width: parent.width
                    spacing: 6

                    Repeater {
                        model: root.resource ? root.resource.tags : []
                        AppBadge {
                            text: "#" + modelData.name
                            badgeColor: Theme.bgSurface
                            borderColor: Theme.borderSubtle
                            textColor: Theme.textSecondary
                        }
                    }
                }
            }

            Rectangle {
                width: parent.width - 40
                height: 1
                color: Theme.borderSubtle
            }

            // Notlar Alanı
            InspectorNotes {
                width: parent.width - 40
                resource: root.resource
            }

            // Alıntılar Özeti (Varsa)
            InspectorHighlights {
                width: parent.width - 40
                resource: root.resource
            }
        }
    }

    // 3. Sabit Alt Yönetim Çubuğu (Düzenle & Sil — ana CTA'dan ayrı)
    Rectangle {
        id: footerBar
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: 1
        height: 46
        color: Theme.bgSidebar

        Rectangle {
            anchors.top: parent.top
            width: parent.width
            height: 1
            color: Theme.borderSubtle
        }

        AppButton {
            id: editButton
            anchors.left: parent.left
            anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            implicitHeight: 30
            text: "Düzenle"
            iconName: "fa5s.edit"
            iconSize: 12
            variant: "ghost"
            onClicked: if (root.resource) root.editRequested(root.resource)
        }

        AppButton {
            id: deleteButton
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            implicitHeight: 30
            text: root.confirmDelete ? "Emin misin?" : "Sil"
            iconName: "fa5s.trash"
            iconSize: 12
            variant: root.confirmDelete ? "danger" : "ghost"
            onClicked: {
                if (root.confirmDelete) {
                    root.confirmDelete = false
                    if (root.resource) bridge.library.deleteResource(root.resource.id)
                } else {
                    root.confirmDelete = true
                }
            }
        }
    }
}
