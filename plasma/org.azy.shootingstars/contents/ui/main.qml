import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    property var stars: []
    property string accountText: ""
    property string summaryText: ""
    property string errorText: ""
    property string refreshedText: "Never refreshed"
    property bool loading: false
    property bool hasLoaded: false

    Plasmoid.icon: "starred-symbolic"
    Plasmoid.title: i18n("OSRS Shooting Stars")
    toolTipMainText: i18n("OSRS Shooting Stars")
    toolTipSubText: hasLoaded
        ? i18np("%1 ranked star — refreshed %2", "%1 ranked stars — refreshed %2", stars.length, refreshedText)
        : i18n("Click to open; data refreshes only on request")

    function refresh() {
        if (loading) {
            return;
        }
        const command = Plasmoid.configuration.command.trim();
        if (!command) {
            errorText = i18n("No refresh command is configured.");
            return;
        }
        loading = true;
        errorText = "";
        executable.connectSource(command);
    }

    function receiveResult(data) {
        loading = false;
        if (data["exit code"] !== 0) {
            const details = (data["stderr"] || "").trim();
            errorText = details || i18n("star_finder.py exited with code %1", data["exit code"]);
            return;
        }

        try {
            const result = JSON.parse(data["stdout"]);
            stars = result.stars || [];
            const account = result.account || {};
            accountText = i18n("%1 — Mining %2, total %3",
                account.username || "?",
                account.mining_level || "?",
                account.total_level || "?");
            summaryText = i18n("%1 eligible of %2 reports",
                result.eligible_count || 0,
                result.report_count || 0);
            if (result.warning) {
                summaryText += " — " + result.warning;
            }
            refreshedText = Qt.formatTime(new Date(), Qt.DefaultLocaleShortDate);
            hasLoaded = true;
            errorText = "";
        } catch (error) {
            errorText = i18n("Could not parse star-finder output: %1", error);
        }
    }

    compactRepresentation: MouseArea {
        id: compact
        Layout.minimumWidth: Kirigami.Units.iconSizes.smallMedium
        Layout.minimumHeight: Kirigami.Units.iconSizes.smallMedium
        hoverEnabled: true
        onClicked: root.expanded = !root.expanded

        Kirigami.Icon {
            anchors.fill: parent
            anchors.margins: Kirigami.Units.smallSpacing
            source: "starred-symbolic"
            active: compact.containsMouse
        }

        BusyIndicator {
            anchors.centerIn: parent
            width: parent.width * 0.7
            height: width
            running: root.loading
            visible: running
        }
    }

    fullRepresentation: Item {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 27
        Layout.minimumHeight: Kirigami.Units.gridUnit * 18
        Layout.preferredWidth: Kirigami.Units.gridUnit * 31
        Layout.preferredHeight: Kirigami.Units.gridUnit * 24

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.smallSpacing

            RowLayout {
                Layout.fillWidth: true

                Kirigami.Heading {
                    text: i18n("Shooting Stars")
                    level: 2
                    Layout.fillWidth: true
                }

                Button {
                    text: root.loading ? i18n("Refreshing…") : i18n("Refresh")
                    icon.name: "view-refresh-symbolic"
                    enabled: !root.loading
                    onClicked: root.refresh()
                }
            }

            Label {
                Layout.fillWidth: true
                visible: root.errorText.length > 0
                text: root.errorText
                color: Kirigami.Theme.negativeTextColor
                wrapMode: Text.WordWrap
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !root.hasLoaded && !root.loading && root.errorText.length === 0

                Column {
                    anchors.centerIn: parent
                    spacing: Kirigami.Units.largeSpacing

                    Kirigami.Icon {
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: Kirigami.Units.iconSizes.huge
                        height: width
                        source: "starred-symbolic"
                    }

                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: i18n("Press Refresh to load stars")
                        color: Kirigami.Theme.disabledTextColor
                    }
                }
            }

            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: root.hasLoaded
                clip: true

                ListView {
                    id: starList
                    model: root.stars
                    spacing: 1

                    delegate: Rectangle {
                        required property var modelData
                        required property int index

                        width: starList.width
                        height: row.implicitHeight + Kirigami.Units.smallSpacing * 2
                        color: index % 2
                            ? Kirigami.Theme.alternateBackgroundColor
                            : Kirigami.Theme.backgroundColor

                        RowLayout {
                            id: row
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.margins: Kirigami.Units.smallSpacing
                            spacing: Kirigami.Units.smallSpacing

                            Label {
                                text: index + 1
                                horizontalAlignment: Text.AlignRight
                                Layout.preferredWidth: Kirigami.Units.gridUnit
                                color: Kirigami.Theme.disabledTextColor
                            }

                            Label {
                                text: "W" + modelData.world
                                font.bold: true
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 2.6
                            }

                            Label {
                                text: "T" + modelData.tier
                                font.bold: true
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 1.5
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0

                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.location
                                    elide: Text.ElideRight
                                }

                                Label {
                                    Layout.fillWidth: true
                                    text: i18n("%1m old · ~%2m · %3",
                                        modelData.age,
                                        modelData.estimated_minutes,
                                        modelData.route)
                                    color: Kirigami.Theme.disabledTextColor
                                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                                    elide: Text.ElideRight
                                }
                            }
                        }
                    }

                    Label {
                        anchors.centerIn: parent
                        visible: root.hasLoaded && root.stars.length === 0
                        text: i18n("No eligible recent stars found")
                        color: Kirigami.Theme.disabledTextColor
                    }
                }
            }

            Label {
                Layout.fillWidth: true
                visible: root.hasLoaded
                text: root.accountText
                elide: Text.ElideRight
                color: Kirigami.Theme.disabledTextColor
            }

            Label {
                Layout.fillWidth: true
                visible: root.hasLoaded
                text: root.summaryText + " — " + i18n("refreshed %1", root.refreshedText)
                elide: Text.ElideRight
                color: Kirigami.Theme.disabledTextColor
                font.pointSize: Kirigami.Theme.smallFont.pointSize
            }
        }
    }

    P5Support.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []

        onNewData: function(source, data) {
            disconnectSource(source);
            root.receiveResult(data);
        }
    }
}
