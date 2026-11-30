# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""License checks: no GPL-2.0-only code next to ours, and the official GPL-3.0 text."""

import hashlib
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GPL3 = "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903"
MARK = "SPDX-License-" + "Identifier:"
# GPL-2.0 without "or later" (GPL-2.0-only, or the bare old identifier); LGPL is not matched,
# and neither are the kernel's "GPL-2.0 WITH Linux-syscall-note" headers.
GPL2_ONLY = re.compile(r"(?<![A-Z])GPL-2\.0(?!-or-later|\+|(-only)? WITH Linux-syscall-note)")
# The Zstandard library is dual licensed; MultiPak uses it under BSD-3-Clause.
DUAL = "BSD-3-Clause OR GPL-2.0-only"
SKIP_DIRS = {".git", "dist", "LICENSES", "__pycache__", ".pytest_cache", ".ruff_cache"}
SKIP_FILES = {"LICENSE", "COPYING-ICONS", "copyright"}


def text_files():
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            path = Path(folder) / name
            if name in SKIP_FILES or path.suffix in (".gz", ".apk", ".png", ".mo"):
                continue
            try:
                yield path, path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue


def test_no_file_is_gpl_2_0_only():
    found = []
    for path, text in text_files():
        for number, line in enumerate(text.splitlines(), 1):
            if MARK in line and GPL2_ONLY.search(line.replace(DUAL, "")):
                found.append(f"{path.relative_to(ROOT)}:{number}")
    assert not found


def test_no_bundled_component_is_gpl_2_0_only():
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    bundled = notice.split("== Bundled with MultiPak ==", 1)[1].split("\n== ", 1)[0]
    assert not GPL2_ONLY.search(bundled.replace(DUAL, ""))


def test_the_gpl_3_0_texts_are_the_official_one():
    texts = [
        ROOT / "LICENSE",
        *sorted((ROOT / "LICENSES").glob("GPL-3.0-*.txt")),
        *sorted((ROOT / "third_party/waydroid/LICENSES").glob("GPL-3.0-*.txt")),
        ROOT / "android/controller/LICENSES/GPL-3.0-only.txt",
    ]
    required = {
        ROOT / "LICENSE",
        ROOT / "LICENSES/GPL-3.0-only.txt",
        ROOT / "LICENSES/GPL-3.0-or-later.txt",
        ROOT / "third_party/waydroid/LICENSES/GPL-3.0-only.txt",
        ROOT / "third_party/waydroid/LICENSES/GPL-3.0-or-later.txt",
        ROOT / "android/controller/LICENSES/GPL-3.0-only.txt",
    }
    assert required <= set(texts)
    assert all(path.is_file() for path in required)
    for path in texts:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == GPL3, path
