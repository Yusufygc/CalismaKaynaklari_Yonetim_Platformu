import QtQuick
import QtQuick.Controls
import "../components"
import "../theme"

// PDF yan panelindeki Kaynakça (OpenAlex referans / atıf yapanlar) sekmesi.
Item {
    id: root

    property var resource: ({})
    property string relatedKind: "references"
    readonly property string paperOpenAlexId: (resource && resource.paper) ? resource.paper.openalexId : ""
    readonly property var related: bridge.citations.relatedPapers
    readonly property var current: related[root.relatedKind]

    Column {
        anchors.centerIn: parent
        width: parent.width - 28
        spacing: 10
        visible: root.paperOpenAlexId === ""

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: "Referans ve atıf listesi için makalenin OpenAlex kaydı gerekir."
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSm
            color: Theme.textMuted
        }

        AppButton {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "OpenAlex'ten Getir"
            iconName: "fa5s.cloud-download-alt"
            variant: "primary"
            onClicked: if (root.resource && root.resource.id) bridge.citations.fetchPaperMetadata(root.resource.id)
        }
    }

    Item {
        anchors.fill: parent
        visible: root.paperOpenAlexId !== ""

        Row {
            id: relatedSwitch
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 8
            spacing: 6

            Repeater {
                model: [
                    { kind: "references", label: "Referanslar" },
                    { kind: "citations", label: "Atıf Yapanlar" }
                ]
                delegate: AppFilterChip {
                    required property var modelData
                    text: modelData.label
                    count: root.related[modelData.kind].items.length
                    isSelected: root.relatedKind === modelData.kind
                    onClicked: root.relatedKind = modelData.kind
                }
            }
        }

        ListView {
            id: relatedList
            anchors.top: relatedSwitch.bottom
            anchors.topMargin: 8
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            clip: true
            spacing: 6
            model: root.current.items
            ScrollBar.vertical: ScrollBar {}

            delegate: PaperListItem {
                required property var modelData
                width: relatedList.width - 16
                x: 8
                paper: modelData
                onSaveRequested: bridge.market.saveMarketResult(modelData)
            }
        }

        Text {
            anchors.centerIn: relatedList
            width: parent.width - 28
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            visible: relatedList.count === 0
            text: root.current.loading
                  ? "Yükleniyor..."
                  : (root.current.error
                     ? root.current.error
                     : (root.relatedKind === "references"
                        ? "Bu makale için referans kaydı bulunamadı."
                        : "Bu makaleye atıf yapan çalışma bulunamadı."))
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSm
            color: root.current.error ? Theme.dangerText : Theme.textMuted
        }
    }
}
