import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami

KCM.SimpleKCM {
    property alias cfg_command: commandField.text

    Kirigami.FormLayout {
        TextField {
            id: commandField
            Kirigami.FormData.label: i18n("Refresh command:")
            Layout.fillWidth: true
            placeholderText: i18n("Command that prints star-finder JSON")
        }

        Label {
            Kirigami.FormData.label: i18n("Network usage:")
            Layout.fillWidth: true
            text: i18n("The command runs only when you press Refresh.")
            wrapMode: Text.WordWrap
        }
    }
}
