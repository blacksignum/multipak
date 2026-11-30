# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Centralized filesystem locations inside the multipak package."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PACKAGE_DIR / "assets"
LOCALES_DIR = PACKAGE_DIR / "locales"
KIRIGAMI_DIR = PACKAGE_DIR / "kirigami"
