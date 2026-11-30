# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Namespaced desktop integration, without overwriting an existing application."""

import base64
import binascii
import configparser
import io
import re
import stat
import tempfile
from pathlib import Path

from multipak import host
from multipak.localization import tr
from multipak.models import Transaction
from multipak.store import Store


def quote_exec(value: str) -> str:
    """Escape two layers: Exec argument quoting, then desktop string escaping."""
    if any(c in value for c in ("\n", "\r", "\0")):
        raise ValueError(tr("Invalid shortcut argument."))
    escaped = "".join("\\" + c if c in '\\"`$' else c for c in value)
    return '"' + escaped.replace("\\", "\\\\").replace("%", "%%") + '"'


def parse_desktop(content: str) -> configparser.ConfigParser:
    """Desktop entries have no INI continuation syntax or duplicate keys."""
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    parser.optionxform = str
    parser.read_string(content)
    if parser.defaults() or any(
        "\n" in value or "\r" in value or "\x00" in value
        for section in parser.sections()
        for value in parser[section].values()
    ):
        raise ValueError(tr("Invalid multiline desktop entry."))
    return parser


def container_app_name(name, container):
    """Use a language-neutral suffix without duplicating previous MultiPak labels."""
    container = re.sub(r"[\x00-\x1f\x7f]", " ", container).replace("\\", "\\\\")
    for suffix in (f" ({container})", f" — {container}"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return f"{name} ({container})"


def label_desktop(entry, container):
    for key in list(entry):
        if key == "Name" or (key.startswith("Name[") and key.endswith("]")):
            entry[key] = container_app_name(entry[key], container)


def migrate_shortcut_names(store):
    """Change only managed launchers' Name lines; retain their identities and commands."""
    with store.lock():
        for tx in store.transactions():
            if tx.status != "installed":
                continue
            if tx.method == "distrobox" or (
                tx.method == "appimage" and tx.appimage_mode == "container"
            ):
                container = tx.container
            else:
                continue
            if not container:
                continue
            for name in tx.launchers:
                try:
                    path = store.launcher(tx, name)
                    if path.is_symlink() or not path.is_file():
                        continue
                    original = path.read_bytes().decode("utf-8")
                    main = False
                    lines = []
                    for line in original.splitlines(keepends=True):
                        if line.strip().startswith("["):
                            main = line.strip() == "[Desktop Entry]"
                        match = (
                            re.fullmatch(
                                r"(Name(?:\[[^\]\r\n]+\])?[ \t]*=[ \t]*)([^\r\n]*)(\r?\n)?", line
                            )
                            if main
                            else None
                        )
                        if match:
                            line = (
                                match[1]
                                + container_app_name(match[2], container)
                                + (match[3] or "")
                            )
                        lines.append(line)
                    updated = "".join(lines)
                    if updated != original:
                        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                            temporary = Path(stream.name)
                            try:
                                stream.write(updated.encode("utf-8"))
                                stream.flush()
                                temporary.chmod(stat.S_IMODE(path.stat().st_mode))
                                temporary.replace(path)
                            finally:
                                temporary.unlink(missing_ok=True)
                except (OSError, UnicodeError, ValueError):
                    continue


def render_desktop(content: str, container: str, executable: str) -> str | None:
    parser = parse_desktop(content)
    if "Desktop Entry" not in parser:
        return None
    main = parser["Desktop Entry"]
    if main.get("Type") != "Application" or main.get("Hidden", "false").lower() == "true":
        return None
    if main.get("NoDisplay", "false").lower() == "true" or not main.get("Exec"):
        return None
    prefix = " ".join(
        quote_exec(x)
        for x in (
            executable,
            "enter",
            "--name",
            container,
            "--no-tty",
            "--no-workdir",
            "--",
        )
    )
    for section in parser.sections():
        entry = parser[section]
        if section != "Desktop Entry" and not section.startswith("Desktop Action "):
            continue
        if "Exec" in entry:
            entry["Exec"] = prefix + " " + entry["Exec"]
        # These refer to the guest environment, and cannot be checked on the host.
        for key in ("TryExec", "Path", "OnlyShowIn", "NotShowIn"):
            entry.pop(key, None)
        # Container icon paths are not host paths. A theme icon can still resolve on host.
        if entry.get("Icon", "").startswith("/"):
            entry["Icon"] = "application-x-executable"
    label_desktop(main, container)
    main["DBusActivatable"] = "false"
    main["X-MultiPak-Container"] = container
    stream = io.StringIO()
    parser.write(stream, space_around_delimiters=False)
    return stream.getvalue()


def _display_name(entry) -> str:
    name = entry.get("name") if isinstance(entry, dict) else None
    if not isinstance(name, str):
        return "?"
    return "".join(c for c in name if c.isprintable())[:120] or "?"


def export_desktops(store: Store, tx: Transaction, desktops: list[dict], log=None) -> int:
    """Export valid shortcuts. An invalid one is skipped with a warning; the package
    is already installed at this point, so one bad file must not fail the installation."""
    executable = host.which("distrobox")
    if not executable:
        raise RuntimeError(tr("Distrobox was not found."))
    count = 0
    for index, entry in enumerate(desktops):
        try:
            content = base64.b64decode(entry["content"], validate=True).decode("utf-8")
            rendered = render_desktop(content, tx.container, executable)
        except (
            KeyError,
            TypeError,
            ValueError,
            binascii.Error,
            configparser.Error,
        ) as error:
            message = tr(
                "The shortcut {0} was skipped because its desktop file is invalid."
            ).format(_display_name(entry))
            tx.warnings.append(message)
            if log is not None:
                log(f"{message} {error}")
            continue
        if rendered is None:
            continue
        name = f"multipak-{tx.id}-{index}.desktop"
        path = store.launcher(tx, name)
        if name not in tx.launchers:
            tx.launchers.append(name)
            store.save(tx)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(rendered, encoding="utf-8")
        temporary.replace(path)
        count += 1
    return count


def register_container_icon(store: Store, tx: Transaction) -> None:
    """Kontainer reads each container's Icon from <container>.desktop on the host."""
    from pathlib import Path

    from multipak.models import valid_environment_name

    if (
        tx.custom_container_name
        or not tx.container_created
        or not tx.container_id
        or not valid_environment_name(tx.container)
    ):
        return
    path = store.applications / f"{tx.container}.desktop"
    # Respect shortcuts/icons already created or customized outside this operation.
    if path.exists() or path.is_symlink():
        return
    executable = host.which("distrobox")
    if not executable:
        return
    # Kontainer's Flatpak explicitly permits this Distrobox icon directory.
    directory = store.applications.parent / "icons" / "distrobox"
    directory.mkdir(parents=True, exist_ok=True)
    logo = directory / "multipak-environment.svg"
    if not logo.exists():
        try:
            with logo.open("xb") as stream:
                svg = Path(__file__).resolve().parents[1] / "kirigami/assets/container.svg"
                stream.write(svg.read_bytes())
        except FileExistsError:
            pass
    title = tx.container
    if title.startswith("MultiPak-"):
        title = "MultiPak - " + title.removeprefix("MultiPak-").replace("-", " ")
    text = (
        "[Desktop Entry]\nType=Application\n"
        f"Name={title}\n"
        f"Exec={quote_exec(executable)} enter --name {quote_exec(tx.container)}\n"
        f"Icon={logo}\nTerminal=true\nNoDisplay=true\n"
        "X-MultiPak-ContainerIcon=true\n"
        f"X-MultiPak-ContainerID={tx.container_id}\n"
    )
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(text)
    except FileExistsError:
        pass


def remove_container_icon(store: Store, tx: Transaction) -> None:
    from multipak.models import valid_environment_name

    if (
        tx.custom_container_name
        or not tx.container_created
        or not tx.container_id
        or not valid_environment_name(tx.container)
    ):
        return
    path = store.applications / f"{tx.container}.desktop"
    if not path.is_file() or path.is_symlink():
        return
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(path.read_text(encoding="utf-8"))
    except (configparser.Error, UnicodeError):
        return
    if (
        parser.get("Desktop Entry", "X-MultiPak-ContainerIcon", fallback="") == "true"
        and parser.get("Desktop Entry", "X-MultiPak-ContainerID", fallback="") == tx.container_id
    ):
        path.unlink()
