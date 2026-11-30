# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Container roles and deterministic names, independent from the user interface."""

import re

from multipak.models import Environment, ExistingEnvironment, container_title


def container_base(environment: Environment, *, resolved_version: str | None = None) -> str:
    family, _, version = environment.id.partition("-")
    target_version = resolved_version or environment.resolved_version or version
    return container_title(family, target_version)


def next_container_name(base: str, names, *, new: bool = False) -> str:
    names = set(names)
    numbered = re.compile(r"C(?:[2-9]|[1-9][0-9]+)-" + re.escape(base) + r"$")
    # Keep the base name for the first container; subsequent creations fill C2, C3, ... gaps.
    has_managed = base in names or any(numbered.fullmatch(name) for name in names)
    if base not in names and (not new or not has_managed):
        return base
    number = 2
    while f"C{number}-{base}" in names:
        number += 1
    return f"C{number}-{base}"


# The shared AppImage container is never the default container for packages.
APPIMAGE_CONTAINER = "MultiPak-AppImages"


def default_environment(environments, profile: Environment) -> ExistingEnvironment | None:
    """MultiPak's own container for this distribution and version, if it has one.

    Its name is the default one, or C2-, C3-... when someone else had taken that name.
    """
    candidates = [
        item
        for item in environments
        if item.matches(profile) and item.multipak_managed and item.name != APPIMAGE_CONTAINER
    ]
    return next(iter(sorted(candidates, key=lambda item: (item.multipak_number, item.name))), None)


def free_container_name(base: str, names) -> str:
    """The default name, or C2-, C3-... when another container already uses it."""
    return next_container_name(base, names)


def display_container_name(name: str) -> str:
    if name.startswith("MultiPak-"):
        return "MultiPak - " + name.removeprefix("MultiPak-").replace("-", " ")
    match = re.fullmatch(r"(C[0-9]+-)?MultiPak-(.+)", name)
    if match:
        return (match[1] or "").replace("-", " - ") + "MultiPak - " + match[2].replace("-", " ")
    return name


def custom_name_error(name, existing_names=()):
    """Name rules shared by package installation and standalone container creation."""
    from multipak.localization import tr
    from multipak.models import reserved_environment_name, valid_environment_name

    name = name.strip()
    if not name:
        return tr("Enter a name for the new container.")
    if len(name) > 63:
        return tr("The name exceeds the 63-character limit.")
    if not all(c.isascii() and (c.isalnum() or c in "._-") for c in name):
        return tr(
            "The name contains unsupported characters. Use unaccented letters, "
            "numbers, dots (.), hyphens (-) or underscores (_)."
        )
    if not valid_environment_name(name):
        return tr("The name cannot start with a dot (.), hyphen (-) or underscore (_).")
    if name in existing_names:
        return tr("A container with that name already exists. Choose another name.")
    if reserved_environment_name(name):
        return tr(
            "Choose a custom name. This name and the MultiPak prefixes are reserved "
            "for containers managed by the application."
        )
    return ""
