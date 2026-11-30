# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Dashboard discovery never adopts personal containers or starts them to inspect metadata."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from multipak.containers import dashboard
from multipak.containers.environments import OWNER_LABEL, parse_os_release


@pytest.mark.parametrize("owned", [True, False])
def test_dashboard_only_reads_release_of_owned_containers(store, monkeypatch, owned):
    calls = []
    identifier = "c" * 64
    labels = {"manager": "distrobox"}
    if owned:
        labels[OWNER_LABEL] = "a" * 32
    data = dict(
        Id=identifier,
        Name="MultiPak-Fedora-43",
        Config={"Labels": labels},
        State={"Status": "exited"},
        ImageName="fedora:43",
    )

    def run(argv, **kwargs):
        calls.append(argv)
        return json.dumps([{"Id": identifier}] if argv[1] == "ps" else [data])

    monkeypatch.setattr(dashboard.host, "which", lambda _: "/usr/bin/podman")
    releases = []
    monkeypatch.setattr(
        dashboard,
        "read_os_release",
        lambda runner, name: releases.append(name) or {"PRETTY_NAME": "Fedora Linux 43"},
    )
    engine = SimpleNamespace(store=store, runner=SimpleNamespace(run=run), _log=lambda _: None)
    rows = dashboard.discover(engine)
    assert bool(rows) is owned
    assert bool(releases) is owned
    assert not any("enter" in argv or "start" in argv for argv in calls)
    if owned:
        assert rows[0]["state_label"] == "Stopped"
        assert rows[0]["version"] == "Fedora Linux 43"


GENTOO = (
    "NAME='Gentoo'\nID='gentoo'\nPRETTY_NAME='Gentoo Linux'\nVERSION='2.18'\nVERSION_ID='2.18'\n"
)


def test_the_release_keeps_the_distribution_name():
    release = parse_os_release(GENTOO)
    assert release == {
        "NAME": "Gentoo",
        "ID": "gentoo",
        "PRETTY_NAME": "Gentoo Linux",
        "VERSION_ID": "2.18",
    }


@pytest.mark.parametrize(
    "release,label",
    [
        (parse_os_release(GENTOO), "Gentoo 2.18"),
        ({"NAME": "Arch Linux", "ID": "arch"}, "Arch Linux"),
        ({"PRETTY_NAME": "Fedora Linux 43"}, "Fedora Linux 43"),
        ({"VERSION_ID": "2.18"}, "Distrobox container"),
    ],
)
def test_the_card_names_the_distribution_and_its_version(store, monkeypatch, release, label):
    identifier = "c" * 64
    data = dict(
        Id=identifier,
        Name="MultiPak-Gentoo",
        Config={"Labels": {"manager": "distrobox", OWNER_LABEL: "a" * 32}},
        State={"Status": "running"},
        ImageName="gentoo/stage3",
    )

    def run(argv, **kwargs):
        return json.dumps([{"Id": identifier}] if argv[1] == "ps" else [data])

    monkeypatch.setattr(dashboard.host, "which", lambda _: "/usr/bin/podman")
    monkeypatch.setattr(dashboard, "read_os_release", lambda runner, name: release)
    engine = SimpleNamespace(store=store, runner=SimpleNamespace(run=run), _log=lambda _: None)
    row = dashboard.discover(engine)[0]
    assert row["version"] == label
    # The details dialog shows the distribution only when it was read, never the fallback.
    assert row["release"] == ("" if label == "Distrobox container" else label)
    # Without a home of its own, the container uses the user's.
    assert row["home"] == str(Path.home())


def test_stats_never_samples_unlisted_or_stopped_containers():
    calls = []
    identifier = "c" * 64

    def run(argv, **kwargs):
        calls.append(argv)
        return json.dumps([{"id": identifier[:12], "cpu_percent": "1%", "mem_usage": "20MB / 8GB"}])

    engine = SimpleNamespace(runner=SimpleNamespace(run=run))
    rows = [dict(id=identifier, state="running"), dict(id="d" * 64, state="exited")]
    assert dashboard.sample(engine, rows)[identifier]["cpu"] == "1%"
    assert calls[0][-1] == identifier and "d" * 64 not in calls[0]


@pytest.mark.parametrize("action", ["attach", "exec", "delete", ""])
def test_dashboard_refuses_unknown_actions_before_running_commands(action):
    with pytest.raises(ValueError, match="Invalid container action"):
        dashboard.act(None, "c" * 64, action)


def test_empty_custom_creation_uses_installer_without_copying_a_package(fake_engine, monkeypatch):
    from multipak.containers.manager import read_record
    from multipak.models import ENVIRONMENTS

    engine = fake_engine
    monkeypatch.setattr(dashboard.host, "which", lambda name: "/usr/bin/" + name)
    original = engine.runner.run

    def run(argv, **kwargs):
        result = original(argv, **kwargs)
        if argv[:2] == ["distrobox", "create"]:
            engine.runner.container["Id"] = "c" * 64
        return result

    monkeypatch.setattr(engine.runner, "run", run)
    monkeypatch.setattr(engine, "_copy_into_guest", lambda *args: pytest.fail("No package to copy"))
    monkeypatch.setattr(dashboard, "discover", lambda engine: [])
    dashboard.create(engine, ENVIRONMENTS[0], "My-apps")
    assert engine.tx is None and not engine.store.transactions()
    record = read_record(engine.store, "My-apps")
    assert record.container_id == "c" * 64 and record.managed_home
    assert (engine.store.environment_directory("My-apps") / "home").is_dir()


@pytest.mark.parametrize("name", ["", "bad/name", "../bad", "MultiPak-Fedora-45", "a" * 64])
def test_custom_creation_rejects_invalid_or_reserved_names(name):
    with pytest.raises(ValueError):
        dashboard.create(None, None, name)


@pytest.mark.parametrize("action", ["start", "stop", "restart"])
def test_power_action_uses_verified_id_and_supported_flags(store, monkeypatch, action):
    from types import SimpleNamespace

    calls = []
    monkeypatch.setattr(dashboard, "verified", lambda *args: SimpleNamespace(name="My-apps"))
    monkeypatch.setattr(dashboard, "discover", lambda *args: [])
    engine = SimpleNamespace(
        store=store, runner=SimpleNamespace(run=lambda argv, **kw: calls.append(argv))
    )
    dashboard.act(engine, "c" * 64, action, [])
    options = [] if action == "start" else ["--time", "10"]
    assert calls == [["podman", action, *options, "c" * 64]]


@pytest.mark.parametrize("state", ["running", "exited"])
def test_recreate_deleted_shortcut_from_installed_package(store, monkeypatch, state):
    import base64

    from multipak.containers.manager import ManagedContainer
    from multipak.integration.guest import MARKER
    from multipak.models import Transaction

    identifier = "c" * 64
    tx = Transaction(
        "a" * 32,
        "MultiPak-Ubuntu-26.04",
        "ubuntu",
        "chatgpt",
        "1",
        "deb",
        "hash",
        status="installed",
        container_id=identifier,
    )
    tx.launchers = [f"multipak-{tx.id}-0.desktop"]
    store.save(tx)
    shortcut = store.launcher(tx, tx.launchers[0])
    shortcut.write_text("old shortcut")
    shortcut.unlink()
    sentinel = store.applications / "personal.desktop"
    sentinel.write_text("keep")
    calls = []
    desktop = b"[Desktop Entry]\nType=Application\nName=ChatGPT\nExec=chatgpt %U\nIcon=chatgpt\n"

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[1] == "inspect":
            return json.dumps([{"State": {"Status": state}}])
        assert argv[:2] == ["podman", "exec"]
        assert identifier in argv and argv[-2:] == ["deb", "chatgpt"]
        return MARKER + json.dumps(
            {
                "desktops": [
                    {"name": "chatgpt.desktop", "content": base64.b64encode(desktop).decode()}
                ]
            }
        )

    monkeypatch.setattr(
        dashboard, "verified", lambda *args: ManagedContainer(tx.container, identifier, "b" * 32)
    )
    monkeypatch.setattr(dashboard, "discover", lambda engine: [])
    monkeypatch.setattr(dashboard.host, "which", lambda _: "/usr/bin/distrobox")
    engine = SimpleNamespace(store=store, runner=SimpleNamespace(run=run), _log=lambda _: None)
    if state == "exited":
        with pytest.raises(ValueError, match="Start the container"):
            dashboard.recreate_shortcuts(engine, identifier, tx.id)
        assert not shortcut.exists()
        assert len(calls) == 1
    else:
        dashboard.recreate_shortcuts(engine, identifier, tx.id)
        text = shortcut.read_text()
        assert "Name=ChatGPT" in text and "distrobox" in text and "chatgpt %U" in text
        assert len(calls) == 2
    assert sentinel.read_text() == "keep"


def test_recreate_shortcut_rejects_application_from_another_container(store, monkeypatch):
    from multipak.containers.manager import ManagedContainer

    monkeypatch.setattr(dashboard, "verified", lambda *args: ManagedContainer("Apps", "c" * 64))
    engine = SimpleNamespace(store=store)
    with pytest.raises(ValueError, match="no longer installed"):
        dashboard.recreate_shortcuts(engine, "c" * 64, "a" * 32)


def test_recreate_container_appimage_shortcut_without_executing_it(store, monkeypatch):
    import threading

    from conftest import make_appimage

    from multipak.containers.manager import ManagedContainer
    from multipak.models import Transaction
    from multipak.process import Runner

    tx = Transaction(
        "a" * 32,
        "Apps",
        "ubuntu",
        "Example",
        "1",
        "appimage",
        "hash",
        method="appimage",
        appimage_mode="container",
        status="installed",
        container_id="c" * 64,
    )
    store.save(tx)
    directory = store.appimage_directory(tx.id)
    directory.mkdir(parents=True, exist_ok=True)
    make_appimage(directory / "application.AppImage")
    monkeypatch.setattr(
        dashboard, "verified", lambda *args: ManagedContainer("Apps", tx.container_id)
    )
    monkeypatch.setattr(dashboard, "discover", lambda engine: [])
    engine = SimpleNamespace(
        store=store, runner=Runner(threading.Event(), lambda _: None), _log=lambda _: None
    )
    dashboard.recreate_shortcuts(engine, tx.container_id, tx.id)
    shortcut = store.applications / f"multipak-{tx.id}-appimage.desktop"
    assert shortcut.is_file()
    assert tx.id in shortcut.read_text() and "launcher.py" in shortcut.read_text()
