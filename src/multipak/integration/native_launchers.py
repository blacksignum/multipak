# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Use stable entry points for native AppImage and Snap integration."""

import os
import re
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile

from multipak import host
from multipak.integration.desktop import quote_exec
from multipak.store import Store

SYSTEM_PYTHON = "/usr/bin/python3"
LEGACY_SCRIPT = re.compile(
    r"lib(?:64)?/python3\.[0-9]+/site-packages/multipak/(appimage|snap)(?:_launcher\.py|/launcher\.py)"
)
# These files were generated with quote_exec, including the desktop escaping layer.
QUOTED = r'"(?:[^"\\\r\n]|\\\\["`$]|\\\\\\\\)*"'
OLD_EXEC = re.compile(
    rf"^Exec[ \t]*=[ \t]*(?:env(?:[ \t]+{QUOTED})+[ \t]+)?"
    rf'(?P<command>"{SYSTEM_PYTHON}"[ \t]+(?P<script>{QUOTED}))(?=[ \t])'
)
BUS_MARKER = re.compile(r"# MultiPak snap ([0-9a-f]{32})")


def native_invocation(kind, script):
    runtime = (host.directories()[0] / "multipak-runtime").resolve()
    entry = runtime / "bin" / f"multipak-{kind}"
    if script.resolve().is_relative_to(runtime) and os.access(entry, os.X_OK):
        return [str(entry)]
    return [SYSTEM_PYTHON, str(script)]


def _replace_exec(line, entry, runtime, kind, arguments):
    if not (match := OLD_EXEC.match(line)):
        return line

    script = re.sub(r'\\\\(["`$])|\\\\\\\\', lambda token: token[1] or "\\", match["script"][1:-1])
    try:
        relative = Path(script.replace("%%", "%")).resolve().relative_to(runtime)
    except (OSError, RuntimeError, ValueError):
        return line
    if not (legacy := LEGACY_SCRIPT.fullmatch(relative.as_posix())) or legacy[1] != kind:
        return line
    suffix = line[match.end() :].strip()
    prefix = " ".join(quote_exec(arg) for arg in arguments)
    if not re.match(re.escape(prefix) + r"(?:[ \t]|$)", suffix):
        return line
    return line[: match.start("command")] + quote_exec(str(entry)) + line[match.end() :]


def _rewrite(path, entry, runtime, kind, arguments, *, bus_owner=None):
    try:
        details = path.lstat()
        if not stat.S_ISREG(details.st_mode):
            return
        original = path.read_bytes().decode("utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        return
    if bus_owner is not None and not original.startswith(f"# MultiPak snap {bus_owner}\n"):
        return
    section = ""
    lines = []
    for line in original.splitlines(keepends=True):
        text = line.strip()
        if text.startswith("[") and text.endswith("]"):
            section = text[1:-1]
        if section == ("D-BUS Service" if bus_owner else "Desktop Entry") or (
            bus_owner is None and section.startswith("Desktop Action ")
        ):
            line = _replace_exec(line, entry, runtime, kind, arguments)
        lines.append(line)
    updated = "".join(lines)
    if updated != original:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(updated.encode("utf-8"))
                stream.flush()
                os.fchmod(stream.fileno(), stat.S_IMODE(details.st_mode))
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


def migrate_native_launchers(data, bin_dir):
    """Retarget recorded native launchers after pip installs the current entry points."""
    root = data / "multipak/installations"
    if not root.is_dir():
        return
    store = Store(root, data / "applications")
    home = Path.home()
    runtime = bin_dir.parent.resolve()
    entries = {kind: bin_dir / f"multipak-{kind}" for kind in ("appimage", "snap")}
    snap_ids = set()
    with store.lock(wait=5):
        for tx in store.transactions():
            if tx.method not in entries or not os.access(entries[tx.method], os.X_OK):
                continue
            entry = entries[tx.method]
            for name in tx.launchers if isinstance(tx.launchers, list) else ():
                if not isinstance(name, str):
                    continue
                try:
                    path = store.launcher(tx, name)
                except ValueError:
                    continue
                _rewrite(path, entry, runtime, tx.method, (tx.id,))
            if tx.method == "snap":
                snap_ids.add(tx.id)
                path = home / ".config/autostart" / f"multipak-snap-{tx.id}-services.desktop"
                _rewrite(path, entry, runtime, "snap", ("--services", "login", tx.id))
        if snap_ids:
            for path in (home / ".local/share/dbus-1/services").glob("*.service"):
                if not path.is_file() or path.is_symlink():
                    continue
                try:
                    with path.open("rb") as stream:
                        marker = BUS_MARKER.fullmatch(
                            stream.readline(80).rstrip(b"\r\n").decode("utf-8")
                        )
                except (FileNotFoundError, UnicodeDecodeError):
                    continue
                if marker and marker[1] in snap_ids:
                    _rewrite(
                        path,
                        entries["snap"],
                        runtime,
                        "snap",
                        ("--services", "start", marker[1]),
                        bus_owner=marker[1],
                    )
