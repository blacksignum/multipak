// Copyright © 2026 Goulielmos (for the MultiPak Project)
// SPDX-License-Identifier: GPL-3.0-only

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami
import "BreezeIcons.js" as BreezeIcons

ColumnLayout {
    id: section
    readonly property var controller: manager.distrobox
    property var selected: ({id: "", label: "", apps: []})
    property var entries: controller.rows
    property int indexOffset: 0
    property bool showStatus: true
    // false when the enclosing page shows this section's status and log with its own.
    property bool showLog: showStatus
    property string action: ""
    property bool detailsExpanded: false
    spacing: Kirigami.Units.largeSpacing

    Timer {
        interval: 5000
        repeat: true
        running: section.showStatus && section.visible && !manager.busy
        triggeredOnStart: true
        onTriggered: controller.refreshStats()
    }
    Repeater {
        model: section.entries
        Kirigami.AbstractCard {
            id: card
            required property var modelData
            required property int index
            readonly property int rowIndex: index + section.indexOffset
            objectName: "distroboxContainerCard" + rowIndex
            Layout.fillWidth: true
            contentItem: RowLayout {
                spacing: Kirigami.Units.largeSpacing
                ContainerIcon { backend: "distrobox" }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing
                    Controls.Label {
                        text: card.modelData.label
                        textFormat: Text.PlainText
                        font.bold: true
                        wrapMode: Text.WrapAnywhere
                        Layout.fillWidth: true
                    }
                    RowLayout {
                        Controls.Label {
                            text: card.modelData.version
                            textFormat: Text.PlainText
                            color: Kirigami.Theme.disabledTextColor
                            wrapMode: Text.WordWrap
                        }
                        Rectangle {
                            id: badge
                            readonly property color statusColor: card.modelData.state === "running"
                                ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.disabledTextColor
                            color: Qt.rgba(statusColor.r, statusColor.g, statusColor.b, 0.12)
                            radius: height / 2
                            implicitWidth: stateText.implicitWidth + Kirigami.Units.largeSpacing * 2
                            implicitHeight: stateText.implicitHeight + Kirigami.Units.smallSpacing * 2
                            Controls.Label {
                                id: stateText
                                anchors.centerIn: parent
                                text: card.modelData.state_label
                                color: badge.statusColor
                            }
                        }
                    }
                    Controls.Label {
                        readonly property var counters: controller.stats[card.modelData.id]
                        text: qsTr("CPU: %1    RAM: %2")
                            .arg(counters ? counters.cpu : "—")
                            .arg(counters ? counters.memory : "—")
                        font: Kirigami.Theme.smallFont
                        color: Kirigami.Theme.disabledTextColor
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                    }
                }
                Controls.ToolButton {
                    objectName: "distroboxPower" + card.rowIndex
                    readonly property bool active: card.modelData.state === "running"
                    icon.source: BreezeIcons.source(active ? "process-stop-symbolic" : "media-playback-start", Kirigami.Theme.backgroundColor)
                    text: active ? qsTr("Stop") : qsTr("Start")
                    display: Controls.AbstractButton.IconOnly
                    enabled: !manager.busy && ["running", "exited", "stopped", "created"].indexOf(card.modelData.state) >= 0
                    onClicked: {
                        if (active)
                            section.confirm(card.modelData, "stop");
                        else
                            controller.act(card.modelData.id, "start", card.modelData.apps.map(app => app.id), false);
                    }
                    Controls.ToolTip.visible: hovered
                    Controls.ToolTip.text: text
                }
                Controls.Button {
                    objectName: "distroboxApplications" + card.rowIndex
                    text: qsTr("View applications")
                    enabled: !manager.busy
                    onClicked: { section.selected = card.modelData; appsDialog.open(); }
                }
                Controls.ToolButton {
                    id: moreButton
                    objectName: "distroboxMore" + card.rowIndex
                    icon.source: BreezeIcons.source("view-more-symbolic", Kirigami.Theme.backgroundColor)
                    text: qsTr("More options")
                    display: Controls.AbstractButton.IconOnly
                    enabled: !manager.busy
                    onClicked: menu.open()
                    Controls.ToolTip.visible: hovered
                    Controls.ToolTip.text: text
                    Controls.Menu {
                        id: menu
                        parent: moreButton
                        x: moreButton.width - width
                        y: moreButton.height
                        objectName: "distroboxMenu" + card.rowIndex
                        Controls.MenuItem {
                            objectName: "distroboxUpdate" + card.rowIndex
                            text: qsTr("Update container")
                            icon.source: BreezeIcons.source("system-software-update", Kirigami.Theme.backgroundColor)
                            onTriggered: section.confirm(card.modelData, "update")
                        }
                        Controls.MenuItem {
                            objectName: "distroboxRestart" + card.rowIndex
                            text: qsTr("Restart container")
                            icon.source: BreezeIcons.source("view-refresh", Kirigami.Theme.backgroundColor)
                            enabled: card.modelData.state === "running"
                            onTriggered: section.confirm(card.modelData, "restart")
                        }
                        Controls.MenuItem {
                            objectName: "distroboxDetails" + card.rowIndex
                            text: qsTr("Show details")
                            icon.source: BreezeIcons.source("document-open", Kirigami.Theme.backgroundColor)
                            onTriggered: { section.selected = card.modelData; detailsDialog.open(); }
                        }
                        Controls.MenuItem {
                            objectName: "distroboxRemove" + card.rowIndex
                            text: qsTr("Remove container")
                            icon.source: BreezeIcons.source("edit-delete", Kirigami.Theme.backgroundColor)
                            onTriggered: section.confirm(card.modelData, "remove")
                        }
                    }
                }
            }
        }
    }
    RowLayout {
        visible: section.showLog && (controller.busy || controller.status.length > 0)
        Layout.fillWidth: true
        Controls.BusyIndicator { running: controller.busy; visible: running }
        Controls.Label {
            text: controller.status
            textFormat: Text.PlainText
            color: controller.hasError ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }
    Controls.ToolButton {
        objectName: "distroboxDetailsButton"
        visible: section.showLog && controller.logs.length > 0
        text: section.detailsExpanded ? qsTr("Hide details") : qsTr("Show details")
        onClicked: section.detailsExpanded = !section.detailsExpanded
    }
    LogView {
        visible: section.showLog && section.detailsExpanded && controller.logs.length > 0
        text: visible ? controller.logs : ""
        Layout.fillWidth: true
        Layout.preferredHeight: Kirigami.Units.gridUnit * 9
    }
    function confirm(row, action) {
        section.selected = row;
        section.action = action;
        deleteHome.checked = false;
        confirmation.open();
    }
    Controls.Dialog {
        id: confirmation
        objectName: "distroboxConfirmation"
        parent: Controls.Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 40, Kirigami.Units.gridUnit * 30)
        title: section.action === "remove" ? qsTr("Remove container")
            : section.action === "update" ? qsTr("Update container")
            : section.action === "restart" ? qsTr("Restart container") : qsTr("Stop container")
        modal: true
        // Own buttons: the platform theme's standard texts are not translated.
        footer: Controls.DialogButtonBox {
            Controls.Button {
                text: qsTr("Cancel")
                Controls.DialogButtonBox.buttonRole: Controls.DialogButtonBox.RejectRole
            }
            Controls.Button {
                text: qsTr("OK")
                Controls.DialogButtonBox.buttonRole: Controls.DialogButtonBox.AcceptRole
            }
        }
        contentItem: ColumnLayout {
            Controls.Label {
                text: section.action === "remove"
                    ? qsTr("Remove %1 and all applications inside it? The home folder will be preserved unless selected below.").arg(section.selected.label)
                    : section.action === "update"
                        ? qsTr("Update all packages in %1? This affects every application in the container.").arg(section.selected.label)
                        : qsTr("Applications running in %1 will close. Unsaved work may be lost.").arg(section.selected.label)
                textFormat: Text.PlainText
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Controls.Label {
                text: qsTr("Registered applications: %1").arg(section.selected.apps.map(app => app.name).join(", ") || qsTr("None"))
                textFormat: Text.PlainText
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Controls.CheckBox {
                id: deleteHome
                objectName: "distroboxDeleteHome"
                text: qsTr("Also delete the container's home folder")
                visible: section.action === "remove" && section.selected.managed_home === true
            }
            Controls.Label {
                visible: deleteHome.visible && deleteHome.checked
                text: qsTr("Files in this home folder will be permanently deleted.")
                color: Kirigami.Theme.negativeTextColor
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }
        onAccepted: controller.act(section.selected.id, section.action,
            section.selected.apps.map(app => app.id), deleteHome.visible && deleteHome.checked)
    }
    Controls.ApplicationWindow {
        id: appsDialog
        objectName: "distroboxApplicationsWindow"
        transientParent: section.Window.window
        title: qsTr("Applications in %1").arg(section.selected.label)
        flags: Qt.Window
        modality: Qt.NonModal
        visible: false
        width: Kirigami.Units.gridUnit * 32
        height: Math.ceil(Math.max(minimumHeight, Math.min(
            appList.implicitHeight + Kirigami.Units.largeSpacing * 4,
            Screen.desktopAvailableHeight * 0.7
        )))
        minimumWidth: Kirigami.Units.gridUnit * 28
        minimumHeight: Kirigami.Units.gridUnit * 4
        color: palette.window
        property bool shortcutRequested: false
        function open() {
            shortcutRequested = false;
            show();
            raise();
            requestActivate();
        }
        readonly property var applications: controller.rows.find(row => row.id === section.selected.id)?.apps || []
        Controls.ScrollView {
            id: appScroll
            parent: appsDialog.contentItem
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing * 2
            contentWidth: availableWidth
            ColumnLayout {
                id: appList
                width: appScroll.availableWidth
                Controls.Label {
                    visible: appsDialog.applications.length === 0
                    text: qsTr("No applications registered in this container.")
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: appsDialog.applications
                    Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: appRow.implicitHeight + Kirigami.Units.largeSpacing * 2
                        color: Kirigami.Theme.alternateBackgroundColor
                        border.color: Kirigami.Theme.disabledTextColor
                        border.width: 1
                        radius: Kirigami.Units.smallSpacing
                        RowLayout {
                            id: appRow
                            anchors.fill: parent
                            anchors.margins: Kirigami.Units.largeSpacing
                            spacing: Kirigami.Units.largeSpacing
                            Kirigami.Icon {
                                source: modelData.icon
                                Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                                Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                            }
                            Controls.Label {
                                text: modelData.name
                                textFormat: Text.PlainText
                                font.bold: true
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                            }
                            Controls.Button {
                                text: qsTr("Open")
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 5
                                enabled: !manager.busy
                                onClicked: controller.openApplication(section.selected.id, modelData.id)
                            }
                            Controls.Button {
                                text: qsTr("Recreate shortcut")
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 8
                                enabled: !manager.busy
                                onClicked: {
                                    appsDialog.shortcutRequested = true;
                                    controller.recreateShortcut(section.selected.id, modelData.id);
                                }
                            }
                        }
                    }
                }
                Controls.Label {
                    visible: appsDialog.shortcutRequested && controller.status.length > 0
                    text: controller.status
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                    color: controller.hasError ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                }
            }
        }
    }
    // Laid out like the Android containers' details.
    Controls.Dialog {
        id: detailsDialog
        objectName: "distroboxDetailsDialog"
        parent: Controls.Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 40, Kirigami.Units.gridUnit * 30)
        title: qsTr("Show details")
        modal: true
        // Own buttons: the platform theme's standard texts are not translated.
        footer: Controls.DialogButtonBox {
            Controls.Button {
                text: qsTr("Close")
                Controls.DialogButtonBox.buttonRole: Controls.DialogButtonBox.RejectRole
            }
        }
        contentItem: Controls.Label {
            objectName: "distroboxDetailsText"
            readonly property var info: section.selected
            readonly property string unavailable: qsTr("Not available")
            text: [
                qsTr("Name: %1").arg(info.label || unavailable),
                qsTr("Container ID: %1").arg(info.id || unavailable),
                qsTr("Distribution: %1").arg(info.release || unavailable),
                qsTr("State: %1").arg(info.state_label || unavailable),
                qsTr("Image: %1").arg(info.image || unavailable),
                qsTr("Home folder: %1").arg(info.home || unavailable)
            ].join("\n\n")
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
        }
    }
}
