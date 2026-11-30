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


PNG_48 = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (48).to_bytes(4, "big") * 2 + b"rest"


def _icon_app(store, letter, icon_name="chatgpt", icon=PNG_48, extension=".png"):
    from multipak.integration.desktop import save_package_icon
    from multipak.models import Transaction

    tx = Transaction(letter * 32, "Apps", "image", "app", "1.0", "deb", "", status="installed")
    name = f"multipak-{tx.id}-0.desktop"
    tx.launchers.append(name)
    store.save(tx)
    store.applications.mkdir(parents=True, exist_ok=True)
    store.launcher(tx, name).write_text(
        f"[Desktop Entry]\nType=Application\nName=App\nExec=app\nIcon={icon_name}\n"
    )
    save_package_icon(store, tx, icon, extension)
    return tx


def test_a_container_icon_joins_the_host_theme_under_its_launcher_name(store):
    from multipak.integration.desktop import export_icons, remove_exported_icons

    tx = _icon_app(store, "a")
    export_icons(store, tx)
    exported = store.applications.parent / "icons/hicolor/48x48/apps/chatgpt.png"
    assert exported.read_bytes() == PNG_48
    assert tx.exported_icons == [str(exported)]
    remove_exported_icons(store, tx)
    assert not exported.exists()


def test_an_icon_already_on_the_host_is_neither_replaced_nor_removed(store):
    from multipak.integration.desktop import export_icons, remove_exported_icons

    existing = store.applications.parent / "icons/hicolor/128x128/apps/chatgpt.png"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"theirs")
    tx = _icon_app(store, "a")
    export_icons(store, tx)
    assert tx.exported_icons == []
    remove_exported_icons(store, tx)
    assert existing.read_bytes() == b"theirs"


def test_a_shared_icon_stays_while_another_installation_uses_it(store):
    from multipak.integration.desktop import export_icons, remove_exported_icons

    first, second = _icon_app(store, "a"), _icon_app(store, "b")
    export_icons(store, first)
    export_icons(store, second)
    exported = store.applications.parent / "icons/hicolor/48x48/apps/chatgpt.png"
    remove_exported_icons(store, first)
    store.remove_directory(first)
    assert exported.exists()
    second = next(tx for tx in store.transactions() if tx.id == second.id)
    remove_exported_icons(store, second)
    assert not exported.exists()


def test_an_svg_icon_is_scalable_and_odd_names_are_ignored(store):
    from multipak.integration.desktop import export_icons

    tx = _icon_app(store, "a", icon_name="org.example.App", icon=b"<svg/>", extension=".svg")
    export_icons(store, tx)
    assert tx.exported_icons == [
        str(store.applications.parent / "icons/hicolor/scalable/apps/org.example.App.svg")
    ]
    other = _icon_app(store, "b", icon_name="../escape")
    export_icons(store, other)
    assert other.exported_icons == []


def test_the_container_reads_the_icon_its_launcher_names(tmp_path):
    import base64

    from multipak.integration.guest import launcher_icon

    def make(relative, data):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path).replace(str(tmp_path), "")

    desktop = {"content": base64.b64encode(b"[Desktop Entry]\nIcon=demo\n").decode()}
    files = [
        make("usr/share/icons/hicolor/48x48/apps/demo.png", PNG_48),
        make("usr/share/icons/hicolor/256x256/apps/demo.png", PNG_48 + b"256"),
        make("usr/share/icons/hicolor/256x256/apps/other.png", b"other"),
        make("opt/demo/demo.png", b"not a theme"),
    ]
    import multipak.integration.guest as guest

    original = guest.Path
    guest.Path = lambda value: original(str(tmp_path) + value)
    try:
        found = launcher_icon(files, [desktop])
        assert base64.b64decode(found["icon"]).endswith(b"256")
        files.append(make("usr/share/icons/hicolor/scalable/apps/demo.svg", b"<svg/>"))
        found = launcher_icon(files, [desktop])
        assert found["icon_extension"] == ".svg"
        assert launcher_icon(files, []) == {}
    finally:
        guest.Path = original


def test_the_launcher_icon_replaces_the_guessed_one_only_when_valid(store):
    import base64

    from multipak.integration.desktop import save_launcher_icon

    tx = _icon_app(store, "a", icon=b"<svg/>", extension=".svg")
    directory = store.directory(tx.id)
    save_launcher_icon(
        store, tx, {"icon": base64.b64encode(b"fake").decode(), "icon_extension": ".png"}
    )
    assert (directory / "icon.svg").exists() and not (directory / "icon.png").exists()
    save_launcher_icon(
        store, tx, {"icon": base64.b64encode(PNG_48).decode(), "icon_extension": ".png"}
    )
    assert (directory / "icon.png").read_bytes() == PNG_48
    assert not (directory / "icon.svg").exists()
