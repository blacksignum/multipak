# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Build the deterministic privileged installation bundle: system RPM installation and the
Android runtime."""

import gzip
import hashlib
import io
import re
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/multipak"
FILES = {
    "privileged_helper.py": "system/privileged_helper.py",
    "privileged_files.py": "system/privileged_files.py",
    "system_install_helper.py": "system/system_install_helper.py",
    "android_instances_helper.py": "android/instances_helper.py",
    "android_upgrade_helper.py": "android/upgrade_helper.py",
    "android_data_helper.py": "android/data_helper.py",
    "android_translation_helper.py": "android/translation_helper.py",
    "android_initializer.py": "android/initializer.py",
    "assets/waydroid-runtime.tar.gz": "assets/waydroid-runtime.tar.gz",
}
files = {name: (SOURCE / rel).read_bytes() for name, rel in FILES.items()}
files["multipak.policy"] = (ROOT / "packaging/polkit/io.github.multipak.manage.policy").read_bytes()
for name in ("LICENSE", "NOTICE"):
    files[name] = (ROOT / name).read_bytes()
buffer = io.BytesIO()
with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as archive:
    for name, data in sorted(files.items()):
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.mode = 0o644
        info.mtime = 0
        archive.addfile(info, io.BytesIO(data))
compressed = io.BytesIO()
with gzip.GzipFile(fileobj=compressed, mode="wb", compresslevel=6, mtime=0) as stream:
    stream.write(buffer.getbuffer())
data = compressed.getvalue()
digest = hashlib.sha256(data).hexdigest()
(SOURCE / "assets/privileged.tar.gz").write_bytes(data)
(SOURCE / "assets/privileged.sha256").write_text(digest + "\n")
bootstrap = SOURCE / "system/bootstrap_helpers.py"
updated, replacements = re.subn(
    r'BUNDLE_SHA256 = "[^"]+"',
    'BUNDLE_SHA256 = "' + digest + '"',
    bootstrap.read_text(),
    count=1,
)
if replacements != 1:
    raise SystemExit("Could not update BUNDLE_SHA256 in bootstrap_helpers.py")
bootstrap.write_text(updated)
print("Privileged bundle:", digest)
