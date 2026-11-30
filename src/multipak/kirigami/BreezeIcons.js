// Copyright © 2026 Goulielmos (for the MultiPak Project)
// SPDX-License-Identifier: GPL-3.0-only

.pragma library

function variantFor(background) {
    const brightness = 0.2126 * background.r + 0.7152 * background.g + 0.0722 * background.b;
    return brightness < 0.5 ? "dark" : "light";
}

function source(name, background) {
    return Qt.resolvedUrl("assets/breeze/" + variantFor(background) + "/" + name + ".svg");
}
