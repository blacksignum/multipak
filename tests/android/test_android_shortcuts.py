# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from multipak.android.backend import _launcher
from multipak.android.menu import register_installed
from multipak.models import Package, Transaction


def transaction(store):
    tx = Transaction(
        "a" * 32,
        "Android",
        "",
        "com.whatsapp",
        "1",
        "android",
        "",
        method="waydroid",
        status="installed",
        android_instance_id="androida",
        android_package_id="com.whatsapp",
        android_environment_label="Android A",
    )
    store.save(tx)
    return tx


def exported(instance="androida", label="WhatsApp"):
    return (
        "[Desktop Entry]\nType=Application\n"
        f"Name={label}\nExec=/usr/local/bin/multipak-waydroid --instance {instance} "
        "app launch com.whatsapp\nIcon=whatsapp\nCategories=X-WayDroid-App;\n"
    )


@pytest.mark.parametrize("during_write", [False, True])
def test_async_android_export_uses_one_filename_and_preserves_real_name(
    store, monkeypatch, during_write
):
    tx = transaction(store)
    name = "multipak-waydroid.androida.com.whatsapp.desktop"
    path = store.launcher(tx, name)
    engine = SimpleNamespace(store=store)
    package = Package(Path("app.apk"), "android", "com.whatsapp", "1", "x86")
    if during_write:
        link = os.link

        def export_then_link(source, destination):
            path.write_text(exported())
            return link(source, destination)

        monkeypatch.setattr(os, "link", export_then_link)
    _launcher(engine, tx, package)
    if not during_write:
        path.write_text(exported())
    _launcher(engine, tx, package)
    assert list(store.applications.glob("*.desktop")) == [path]
    assert path.read_text() == exported()
    assert store.transactions()[0].launchers == [name]
    assert not list(store.applications.glob("*.tmp"))


def test_register_installed_apps_adds_only_managed_launchers_to_the_menu(store):
    tx = transaction(store)
    name = "multipak-waydroid.androida.com.whatsapp.desktop"
    shortcut = store.launcher(tx, name)
    shortcut.write_text(exported())
    other = store.applications / "multipak-waydroid.androidb.com.whatsapp.desktop"
    other.write_text(exported("androidb"))
    personal = store.applications / "waydroid.com.whatsapp.desktop"
    personal.write_text("personal launcher")

    for _ in range(2):
        register_installed(store)

    config = Path(os.environ["XDG_CONFIG_HOME"])
    merged = ElementTree.fromstring(
        (config / "menus/plasma-applications-merged/multipak-android.menu").read_text()
    )
    assert [element.text for element in merged.findall("Menu/Include/Filename")] == [name]
    assert shortcut.read_text() == exported()
    assert other.read_text() == exported("androidb")
    assert personal.read_text() == "personal launcher"


def test_owned_launcher_permission_does_not_extend_to_other_instances_or_packages(store):
    tx = transaction(store)
    for name in (
        "multipak-waydroid.androidb.com.whatsapp.desktop",
        "multipak-waydroid.androida.com.instagram.android.desktop",
        "waydroid.com.whatsapp.desktop",
        "../outside.desktop",
    ):
        with pytest.raises(ValueError):
            store.launcher(tx, name)
    with pytest.raises(ValueError):
        store.launcher(
            replace(tx, method="distrobox"), "multipak-waydroid.androida.com.whatsapp.desktop"
        )


@pytest.mark.parametrize("flatpak", [False, True])
def test_instance_start_shortcuts_have_stable_names_and_use_waydroid_menu(
    store, monkeypatch, flatpak
):
    from multipak import host
    from multipak.android import instances

    monkeypatch.setattr(host, "is_flatpak", lambda: flatpak)
    data = store.applications.parent
    config = data / "config"
    monkeypatch.setattr(host, "directories", lambda: (data, config))
    monkeypatch.setattr(
        instances,
        "discover",
        lambda runner: [
            {"id": "androida", "label": "MultiPak-Android-13"},
            {"id": "androidb", "label": "Jogos"},
        ],
    )
    for _ in range(2):
        instances.sync_shortcuts(None)
    for identifier, label in (("androida", "MultiPak-Android-13"), ("androidb", "Jogos")):
        path = store.applications / f"multipak-waydroid-{identifier}.desktop"
        import configparser
        import shlex

        parser = configparser.ConfigParser(interpolation=None)
        parser.read(path)
        entry = parser["Desktop Entry"]
        assert entry["Name"] == f"Waydroid ({label})"
        command = shlex.split(entry["Exec"])
        assert command[-1] == identifier
        assert ("--command=multipak-android" in command) is flatpak
        assert entry["Categories"] == "X-WayDroid-App;"
        assert Path(entry["Icon"]).is_file()
    assert len(list(store.applications.glob("multipak-waydroid-*.desktop"))) == 2
    menu = ElementTree.fromstring(
        (config / "menus/plasma-applications-merged/multipak-android.menu").read_text()
    )
    assert menu.findtext("Menu/Name") == "Waydroid"


def test_start_shortcut_starts_selected_instance_before_opening_android(monkeypatch):
    from multipak.android import launcher

    calls = []

    class Android:
        def __init__(self, runner, identifier):
            calls.append(identifier)

        def ready(self):
            calls.append("ready")

        def command(self, *args):
            calls.append(args)

    monkeypatch.setattr(launcher, "InstanceWaydroid", Android)
    monkeypatch.setattr(launcher.sys, "argv", ["multipak-android", "androidb"])
    assert launcher.main() == 0
    assert calls == ["androidb", "ready", ("show-full-ui",)]


def test_start_shortcut_failure_is_reported_without_opening_other_instances(monkeypatch):
    from multipak.android import launcher

    def fail(*args):
        raise RuntimeError("instance unavailable")

    notifications = []
    monkeypatch.setattr(launcher, "InstanceWaydroid", fail)
    monkeypatch.setattr(launcher, "notify", lambda *args: notifications.append(args))
    monkeypatch.setattr(launcher.sys, "argv", ["multipak-android", "androidb"])
    assert launcher.main() == 1
    assert notifications[0][1] == "instance unavailable"


def test_removing_instance_removes_its_start_shortcut_and_keeps_other_androids(store, monkeypatch):
    from multipak import host
    from multipak.android import instances
    from multipak.system import privileged

    data = store.applications.parent
    monkeypatch.setattr(host, "directories", lambda: (data, data / "config"))
    monkeypatch.setattr(host, "is_flatpak", lambda: False)
    for identifier in ("androida", "androidb"):
        instances.register_shortcut({"id": identifier, "label": identifier})
    personal = store.applications / "Waydroid.desktop"
    personal.write_text("personal")
    calls = []
    monkeypatch.setattr(
        privileged, "call", lambda *args, **kw: calls.append(args) or "MULTIPAK_ANDROID_REMOVED\n"
    )
    monkeypatch.setattr(
        instances, "keep_ready_path", lambda identifier: data / (identifier + ".autostart")
    )
    instances.remove(None, "androida")
    assert not (store.applications / "multipak-waydroid-androida.desktop").exists()
    assert (store.applications / "multipak-waydroid-androidb.desktop").is_file()
    assert personal.read_text() == "personal"
    assert calls[0][3] == "androida"


def test_creation_registers_start_shortcut_only_after_android_confirms(store, monkeypatch):
    from multipak import host
    from multipak.android import instances
    from multipak.system import privileged

    data = store.applications.parent
    monkeypatch.setattr(host, "directories", lambda: (data, data / "config"))
    monkeypatch.setattr(host, "is_flatpak", lambda: False)
    monkeypatch.setattr(instances, "ensure_runtime", lambda runner: None)
    monkeypatch.setattr(privileged, "call", lambda *args, **kw: "MULTIPAK_ANDROID_CREATED\n")
    instances.create(None, "android-13", "Meu Android", instance_id="androida")
    assert (store.applications / "multipak-waydroid-androida.desktop").is_file()
    monkeypatch.setattr(privileged, "call", lambda *args, **kw: "creation failed")
    with pytest.raises(RuntimeError, match="not confirmed"):
        instances.create(None, "android-11", "Outro Android", instance_id="androidb")
    assert not (store.applications / "multipak-waydroid-androidb.desktop").exists()
