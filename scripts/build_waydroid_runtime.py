# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Build the reviewed, vendored Waydroid runtime as a deterministic resource."""

import gzip
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024

root = Path(__file__).resolve().parents[1]
source = root / "third_party/waydroid"
buffer = io.BytesIO()
with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as archive:
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        if (
            not path.is_file()
            or {"__pycache__", ".ruff_cache", ".pytest_cache"}.intersection(path.parts)
            or path.suffix == ".pyc"
        ):
            continue
        member = tarfile.TarInfo(name)
        data = path.read_bytes()
        if len(data) > MAX_FILE_BYTES:
            raise SystemExit(
                f"{path.relative_to(root)} exceeds the {MAX_FILE_BYTES} byte runtime entry limit"
            )
        member.size = len(data)
        member.mtime = 0
        member.mode = 0o755 if path.suffix == ".sh" or path.name == "multipak-waydroid" else 0o644
        archive.addfile(member, io.BytesIO(data))
compressed = io.BytesIO()
with gzip.GzipFile(fileobj=compressed, mode="wb", compresslevel=6, mtime=0) as stream:
    stream.write(buffer.getbuffer())
data = compressed.getvalue()
if len(data) > MAX_ARCHIVE_BYTES:
    raise SystemExit(
        f"waydroid-runtime.tar.gz ({len(data)} bytes) exceeds the {MAX_ARCHIVE_BYTES} byte limit"
    )
digest = hashlib.sha256(data).hexdigest()
(root / "src/multipak/assets/waydroid-runtime.tar.gz").write_bytes(data)
helper = root / "src/multipak/android/instances_helper.py"
updated, replacements = re.subn(
    r"RUNTIME_SHA256 = ['\"][^'\"]+['\"]",
    "RUNTIME_SHA256 = " + json.dumps(digest),
    helper.read_text(),
    count=1,
)
if replacements != 1:
    raise SystemExit("Could not update RUNTIME_SHA256 in android/instances_helper.py")
helper.write_text(updated)
print("Waydroid 1.6.3 instance runtime:", len(data), "bytes; sha256", digest)
