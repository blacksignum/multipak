// Copyright © 2026 Goulielmos (for the MultiPak Project)
// SPDX-License-Identifier: GPL-3.0-only

import QtQuick
import org.kde.kirigami as Kirigami
import "BreezeIcons.js" as BreezeIcons

// Shared logo sizing for container cards in the installer and manager.
Item {
    id: root
    property string backend: "distrobox"
    readonly property url source: backend === "waydroid"
        ? Qt.resolvedUrl("assets/waydroid.png")
        : BreezeIcons.source("distrobox", Kirigami.Theme.backgroundColor)
    implicitWidth: Kirigami.Units.iconSizes.large
    implicitHeight: implicitWidth
    Accessible.ignored: true

    Kirigami.Icon {
        anchors.centerIn: parent
        // The official Distrobox SVG has wider transparent margins than the PNG.
        width: root.width * (root.backend === "distrobox" ? 1.5 : 1)
        height: root.height * (root.backend === "distrobox" ? 1.5 : 1)
        roundToIconSize: false
        source: root.source
        Accessible.ignored: true
    }
}
