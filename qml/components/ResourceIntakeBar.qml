import QtQuick
import QtQuick.Dialogs
import "../theme"

// Kaynak formunun altindaki hizli PDF / klasor / BibTeX-RIS yukleme (yeni kayit)
// veya mevcut kaynaga PDF baglama (duzenleme) dugmeleri ve dosya secim pencereleri.
Item {
    id: root

    property int resourceId: 0
    property int importsInFlight: 0
    property int importsSucceeded: 0

    signal importCompleted()

    implicitHeight: buttonRow.implicitHeight

    FileDialog {
        id: pdfFileDialog
        title: "PDF Dosyası Seç"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["PDF dosyaları (*.pdf)"]
        onAccepted: {
            if (selectedFiles.length > 1) {
                bridge.library.intake.importPaths(selectedFiles)
                root.importCompleted()
                return
            }
            root.importsInFlight = selectedFiles.length
            root.importsSucceeded = 0
            for (const file of selectedFiles)
                bridge.library.importLocalPdf(file)
        }
    }

    FolderDialog {
        id: folderDialog
        title: "PDF Klasörü Seç"
        onAccepted: {
            bridge.library.intake.importFolder(selectedFolder)
            root.importCompleted()
        }
    }

    FileDialog {
        id: bibFileDialog
        title: "BibTeX veya RIS Dosyası Seç"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Kaynakça dosyaları (*.bib *.bibtex *.ris)"]
        onAccepted: {
            bridge.library.intake.importBibliography(selectedFile)
            root.importCompleted()
        }
    }

    FileDialog {
        id: attachPdfDialog
        title: "Bu Kaynağa PDF Bağla"
        fileMode: FileDialog.OpenFile
        nameFilters: ["PDF dosyaları (*.pdf)"]
        onAccepted: {
            if (root.resourceId > 0)
                bridge.library.intake.attachPdf(root.resourceId, selectedFile)
        }
    }

    Connections {
        target: bridge.library
        function onPdfImportFinished(ok) {
            if (root.importsInFlight === 0) return
            root.importsInFlight--
            if (ok) root.importsSucceeded++
            if (root.importsInFlight === 0 && root.importsSucceeded > 0)
                root.importCompleted()
        }
    }

    Connections {
        target: bridge.library.intake
        function onPdfAttached(attachedId, ok) {
            if (ok && attachedId === root.resourceId)
                root.importCompleted()
        }
    }

    Row {
        id: buttonRow
        spacing: 8

        AppButton {
            visible: root.resourceId === 0
            text: "PDF Yükle"
            iconName: "fa5s.file-pdf"
            variant: "subtle"
            implicitHeight: 32
            onClicked: pdfFileDialog.open()
        }

        AppButton {
            visible: root.resourceId === 0
            text: "Klasör"
            iconName: "fa5s.folder-open"
            variant: "subtle"
            implicitHeight: 32
            onClicked: folderDialog.open()
        }

        AppButton {
            visible: root.resourceId === 0
            text: "BibTeX / RIS"
            iconName: "fa5s.file-import"
            variant: "subtle"
            implicitHeight: 32
            onClicked: bibFileDialog.open()
        }

        AppButton {
            objectName: "modalAttachPdfButton"
            visible: root.resourceId > 0
            text: "Bu Kaynağa PDF Bağla"
            iconName: "fa5s.paperclip"
            variant: "subtle"
            implicitHeight: 32
            onClicked: attachPdfDialog.open()
        }
    }
}
