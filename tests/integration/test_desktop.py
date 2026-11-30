# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import configparser

import pytest

from multipak.integration.desktop import quote_exec, render_desktop


def test_prefixes_all_execs_and_disables_host_only_checks():
    content = (
        "[Desktop Entry]\nType=Application\nName=Demo\nExec=/opt/demo --url %U\n"
        "TryExec=/opt/demo\nPath=/opt\nDBusActivatable=true\nIcon=/opt/icon.png\n"
        "Actions=New;\n[Desktop Action New]\nName=New\nExec=/opt/demo --new %u\n"
    )
    result = render_desktop(content, "multipak-pending-app-abcd", "/usr/bin/distrobox")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(result)
    main = parser["Desktop Entry"]
    assert main["exec"].endswith("/opt/demo --url %U")
    assert '"multipak-pending-app-abcd"' in main["exec"]
    assert "tryexec" not in main
    assert "path" not in main
    assert main["dbusactivatable"] == "false"
    assert main["icon"] == "application-x-executable"
    assert '"/usr/bin/distrobox"' in parser["Desktop Action New"]["exec"]


def test_hidden_and_cli_only_entries_are_not_exported():
    assert (
        render_desktop(
            "[Desktop Entry]\nType=Application\nExec=demo\nNoDisplay=true\n",
            "box",
            "distrobox",
        )
        is None
    )


def test_quotes_literal_percent_and_special_characters():
    result = quote_exec('/a path/100%/$x`"\\')
    assert result.startswith('"') and result.endswith('"')
    assert "100%%" in result
    assert "\\\\$" in result


def test_export_labels_localized_names_but_not_desktop_actions():
    content = (
        "[Desktop Entry]\nType=Application\nName=Music\nName[pt_BR]=Música\nExec=music %U\n"
        "[Desktop Action New]\nName=New window\nExec=music --new\n"
    )
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read_string(render_desktop(content, "My Apps", "/usr/bin/distrobox"))
    assert parser["Desktop Entry"]["Name"] == "Music (My Apps)"
    assert parser["Desktop Entry"]["Name[pt_BR]"] == "Música (My Apps)"
    assert parser["Desktop Action New"]["Name"] == "New window"


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_name_migration_preserves_paths_commands_and_unmanaged_launchers(store, newline):
    from multipak.integration.desktop import migrate_shortcut_names
    from multipak.models import Transaction

    cases = [
        ("a", "distrobox", "Apps", "Music", "Music (Apps)"),
        ("b", "waydroid", "Android", "WhatsApp (Meu Android)", "WhatsApp (Meu Android)"),
    ]
    paths = []
    for letter, method, container, old, new in cases:
        tx = Transaction(
            letter * 32,
            container,
            "image",
            "package",
            "1",
            "deb",
            "hash",
            method=method,
            status="installed",
            android_instance_id="androida" if method == "waydroid" else "",
            android_environment_label="Meu Android",
        )
        name = f"multipak-{tx.id}-0.desktop"
        tx.launchers = [name]
        store.save(tx)
        path = store.launcher(tx, name)
        original = (
            f"[Desktop Entry]\nName={old}\nExec=unchanged --file %U\nIcon=my-icon\n"
            "\n[Desktop Action New]\nName=New window\nExec=unchanged --new\n"
        )
        original = original.replace("\n", newline)
        path.write_bytes(original.encode())
        path.chmod(0o755)
        paths.append((path, original.replace(f"Name={old}{newline}", f"Name={new}{newline}")))
    personal = store.applications / "personal.desktop"
    personal.write_text("[Desktop Entry]\nName=Personal\nExec=personal\n")
    for _ in range(2):
        migrate_shortcut_names(store)
    for path, expected in paths:
        assert path.read_bytes() == expected.encode()
        assert path.stat().st_mode & 0o777 == 0o755
    assert personal.read_text() == "[Desktop Entry]\nName=Personal\nExec=personal\n"
