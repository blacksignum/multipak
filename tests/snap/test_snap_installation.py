# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import dataclasses
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from support.snap import Opener as Opener
from support.snap import _apply as _apply
from support.snap import fixtures as fixtures
from support.snap import local_store as local_store
from support.snap import make_snap as make_snap
from support.snap import needs_bubble as needs_bubble
from support.snap import needs_squashfs as needs_squashfs
from support.snap import store_reply as store_reply

from multipak.models import Transaction
from multipak.snap import backend as snap
from multipak.snap import meta as snap_meta
from multipak.snap import store as snap_store


@needs_squashfs
def test_install_shortcuts_and_removal_with_shared_components(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    engine = Engine(store, threading.Event())
    package = inspect_package(local_store / "hello-multipak.snap", engine.runner)
    assert package.kind == "snap" and package.snap.name == "hello-multipak"
    assert snap.missing_runtime(store, package.snap) == ["core24", "fake-platform"]
    tx = engine.install_snap(package)
    assert tx.status == "installed"
    assert tx.snap_runtime == ["core24=7", "fake-platform=7"]
    shortcut = store.launcher(tx, tx.launchers[0]).read_text()
    assert f'"{tx.id}" "hello" %U' in shortcut
    assert "X-MultiPak-Method=snap" in shortcut
    assert str(store.snap_directory(tx.id) / "root/meta/gui/icon.png") in shortcut
    assert not (store.snap_directory(tx.id) / "package.snap").exists()
    engine.cleanup(tx)
    assert store.transactions() == []
    assert not store.launcher(tx, tx.launchers[0]).exists()
    assert not any(store.snap_runtime_directory().iterdir())


@needs_squashfs
def test_folders_nobody_may_open_do_not_block_retrying_or_removing(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    # What an earlier, failed extraction of the base left behind.
    staging = store.snap_runtime_directory() / "core24/.7.tmp"
    (staging / "var/lib/snapd/void").mkdir(parents=True)
    (staging / "var/lib/snapd/void").chmod(0)
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    assert tx.status == "installed"
    assert not staging.exists()
    void = store.snap_runtime_directory() / "core24/7/var/lib/snapd/void"
    assert void.is_dir() and void.stat().st_mode & 0o777 == 0
    engine.cleanup(tx)
    assert not any(store.snap_runtime_directory().iterdir())


@needs_squashfs
def test_an_unfinished_shared_snap_folder_is_replaced(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    # A runtime folder holding only empty folders another tool made, without
    # meta/snap.yaml, is not installed, and a new copy can take its place.
    left = store.snap_runtime_directory() / "core24/7"
    (left / "snap/service-test/1").mkdir(parents=True)
    assert snap.installed_runtime(store, "core24") == ""
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    assert tx.status == "installed"
    assert (left / "meta/snap.yaml").is_file() and not (left / "snap/service-test").exists()
    assert [path.name for path in left.parent.iterdir()] == ["7"]
    engine.cleanup(tx)
    assert not any(store.snap_runtime_directory().iterdir())


def test_a_folder_that_cannot_be_removed_is_left_aside(tmp_path, monkeypatch):
    target = tmp_path / "core24/7"
    (target / "snap").mkdir(parents=True)
    monkeypatch.setattr(snap, "remove_tree", lambda path, **_: None)
    snap._set_aside(target)
    assert not target.exists()
    (aside,) = target.parent.iterdir()
    assert aside.name.startswith(".7.stale-") and (aside / "snap").is_dir()
    runtime = SimpleNamespace(snap_runtime_directory=lambda: tmp_path)
    assert snap.installed_runtime(runtime, "core24") == ""
    snap._set_aside(target)  # Nothing there: nothing to do.


@needs_squashfs
def test_a_refused_snap_downloads_nothing(store, local_store, tmp_path):
    from multipak.engine import Engine

    path = make_snap(
        tmp_path / "server",
        {
            "meta/snap.yaml": (
                "name: server\napps:\n  s:\n    command: s\n    daemon: dbus\n",
                0o644,
            )
        },
        tmp_path / "server.snap",
    )
    engine = Engine(store, threading.Event())
    package = snap.inspect_snap(path, engine.runner)
    with pytest.raises(ValueError, match="cannot run yet"):
        engine.install_snap(package)
    assert store.transactions() == []
    assert not store.snap_runtime_directory().exists()


@needs_squashfs
@pytest.mark.skipif(not shutil.which("bwrap"), reason="bubblewrap is needed")
@pytest.mark.skipif(os.geteuid() == 0, reason="snaps run as a regular user")
def test_a_strict_snap_runs_in_its_bubble(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    options, argv = snap.plan_launch(store, tx, "hello", ["one", "two words"])
    result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "ARGS:--flag x1 one two words",
        "CHAIN:yes",
        "from the platform",
        "layout file",
        "BASE",
        "DATA",
    ]
    assert (store.snap_directory(tx.id) / "data/x1/file").read_text() == "data\n"


@pytest.mark.parametrize(
    "argument,expected",
    [
        ("snap://mindustry", "mindustry"),
        ("https://snapcraft.io/mindustry", "mindustry"),
        ("file:///home/user/My%20Apps/tool.snap", Path("/home/user/My Apps/tool.snap")),
        ("/home/user/tool.rpm", Path("/home/user/tool.rpm")),
    ],
)
def test_the_installer_opens_files_and_snap_links(argument, expected):
    pytest.importorskip("PySide6")
    from multipak.kirigami.live import installer_target

    assert installer_target(argument) == expected


def test_hook_settings_come_from_snap_yaml():
    info = snap_meta.parse(
        "name: a\napps:\n  a:\n    command: a\nhooks:\n  install:\n"
        "    command-chain: [bin/prepare]\n    environment:\n      MODE: first\n"
    )
    assert info.hook("install").command_chain == ("bin/prepare",)
    assert info.hook("install").environment == (("MODE", "first"),)
    assert info.hook("configure") == snap_meta.Hook("configure")


@_apply(needs_bubble)
def test_hooks_run_as_root_and_prepare_the_configuration(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap import ctl as snap_ctl

    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "hooked.snap", engine.runner))
    assert tx.status == "installed"
    data = store.snap_directory(tx.id) / "data"
    assert (data / "x1/hook-uid").read_text() == "0\n"
    assert (data / "x1/hook-home").read_text() == "/root/snap/hooked/x1\n"
    assert (store.snap_directory(tx.id) / "root-home/snap/hooked/x1/made-by-hook").exists()
    assert not (store.snap_directory(tx.id) / "root/snap/hooked").exists()
    assert (data / "common/configured").read_text() == "hello\n"
    # The app reads what the hook set, through the same snapctl.
    info, state = snap._context(store, tx)
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    with snap_ctl.Server(channel, info, state):
        options, argv = snap.plan_launch(store, tx, "read", [], channel=channel)
        result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    assert result.stdout.splitlines() == ["hello", "42", "CONNECTED", "NO-COMPONENTS"]
    assert "components" in result.stderr
    # /etc is the base's, but the users are the computer's.
    options, argv = snap.plan_launch(store, tx, "users", [])
    result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    import pwd

    assert pwd.getpwuid(os.getuid()).pw_name + ":" in result.stdout
    # Uninstalling runs the remove script first, and a failing one does not block it.
    remove = store.snap_directory(tx.id) / "root/meta/hooks/remove"
    remove.write_text('#!/bin/sh\nsnapctl get greeting > "$SNAP_COMMON/removed"\nexit 1\n')
    remove.chmod(0o755)
    calls = []
    original = snap.run_hook

    def recording(engine, tx, name, **options):
        calls.append(name)
        original(engine, tx, name, **options)

    snap.run_hook = recording
    try:
        engine.cleanup(tx)
    finally:
        snap.run_hook = original
    assert calls == ["remove"] and store.transactions() == []


@_apply(needs_bubble)
def test_a_failing_hook_stops_the_installation(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    engine = Engine(store, threading.Event())
    with pytest.raises(RuntimeError, match="install script failed") as raised:
        engine.install_snap(inspect_package(local_store / "broken.snap", engine.runner))
    assert "cannot prepare" in str(raised.value)
    (tx,) = store.transactions()
    assert tx.status == "failed" and not tx.launchers


@_apply(needs_bubble)
def test_chosen_components_are_installed_and_others_on_request(store, local_store):

    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.process import Runner
    from multipak.snap import components as snap_components
    from multipak.snap import ctl as snap_ctl

    engine = Engine(store, threading.Event())
    package = inspect_package(local_store / "parts.snap", engine.runner)
    resources = tuple(
        snap_store.Resource(name, "standard", revision, "1", "https://x", "0" * 96, 1)
        for name, revision in (("extra", "3"), ("more", "4"))
    )
    package = dataclasses.replace(package, snap_resources=resources)
    tx = engine.install_snap(package, ["extra", "drivers"])
    assert tx.snap_components == ["extra=3"]  # Kernel modules are never installed.
    assert any("more, drivers" in warning or "drivers" in warning for warning in tx.warnings)
    data = store.snap_directory(tx.id) / "data"
    assert (data / "x1/component-hooks").read_text() == "parts+extra\n"
    info, state = snap._context(store, tx)
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    requests = snap.ComponentRequests(store, tx.id, Runner(threading.Event(), lambda _: None))
    with snap_ctl.Server(channel, info, state, requests):
        options, argv = snap.plan_launch(store, tx, "show", [], channel=channel)
        result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    # The component asked for while the app runs appears at once.
    assert result.stdout.splitlines() == ["extra data", "more data"]
    (saved,) = store.transactions()
    assert saved.snap_components == ["extra=3", "more=4"]
    assert (data / "x1/component-hooks").read_text() == "parts+extra\nparts+more\n"
    assert snap_components.installed(saved) == {"extra": "3", "more": "4"}


def test_services_the_computer_lacks_are_named():
    from multipak.snap import services as snap_services
    from multipak.snap.services import HostState

    interfaces = {"desktop", "calendar-service", "bluez", "audio-playback", "gsettings"}
    state = HostState(
        frozenset({"org.freedesktop.portal.Desktop", "org.freedesktop.Notifications"}),
        frozenset({"org.freedesktop.NetworkManager"}),
        frozenset({"/run/user/1000/pulse/native"}),
    )
    missing = snap_services.missing_features(interfaces, state, "/run/user/1000")
    assert missing == ["calendars (GNOME's evolution-data-server)", "Bluetooth"]
    assert snap_services.needs_settings_file(interfaces, state)
    with_dconf = HostState(state.session | {"ca.desrt.dconf"}, state.system, state.paths)
    assert not snap_services.needs_settings_file(interfaces, with_dconf)
    # Versioned names count, and nothing is reported when a bus could not be read.
    versioned = HostState(
        frozenset({"org.gnome.evolution.dataserver.Calendar8", "org.freedesktop.portal.Desktop"}),
        None,
        frozenset({"/run/user/1000/pulse/native"}),
    )
    assert snap_services.missing_features(interfaces, versioned, "/run/user/1000") == []
    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    (warning,) = snap_meta.limitations(info, services=missing)
    assert "Bluetooth" in warning and "does not have the service" in warning


def test_the_host_is_asked_once_for_buses_and_paths(monkeypatch):
    from multipak import host
    from multipak.snap import services as snap_services

    output = (
        "SESSION\n:1.4 1 x\norg.freedesktop.portal.Desktop 10 xdg-desktop-portal\n"
        "ca.desrt.dconf - - (activatable)\nSYSTEM\nFAILED\nPATHS\n/run/cups/cups.sock\n"
    )
    calls = []

    def run(argv, **options):
        calls.append(argv)
        return SimpleNamespace(stdout=output, returncode=0)

    monkeypatch.setattr(host, "run", run)
    state = snap_services.probe("/run/user/1000")
    assert len(calls) == 1
    assert state.session == {"org.freedesktop.portal.Desktop", "ca.desrt.dconf"}
    assert state.system is None and state.paths == {"/run/cups/cups.sock"}


@_apply(needs_bubble)
def test_settings_go_to_a_file_when_dconf_is_missing(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap.services import HostState

    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "prefs.snap", engine.runner))
    for session, expected in ((frozenset(), "keyfile"), (frozenset({"ca.desrt.dconf"}), "")):
        state = HostState(session, frozenset(), frozenset())
        options, argv = snap.plan_launch(store, tx, "show", [], services=lambda _d, s=state: s)
        result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
        assert result.stdout.strip() == f"BACKEND:{expected}", result.stderr


@needs_squashfs
def test_device_nodes_are_left_out_and_other_special_files_refused(tmp_path):
    from multipak.process import CommandError, Runner

    runner = Runner(threading.Event(), lambda _line: None)
    source = tmp_path / "source"
    (source / "dev").mkdir(parents=True)
    (source / "meta").mkdir()
    (source / "meta/snap.yaml").write_text("name: core26\ntype: base\n")
    (source / "dev/ordinary").write_text("kept\n")
    image = tmp_path / "base.snap"
    devices = ["-p", "dev/null c 666 root root 1 3", "-p", "dev/console c 600 root root 5 1"]
    subprocess.run(
        ["mksquashfs", str(source), str(image), "-noappend", "-quiet", *devices],
        check=True,
        capture_output=True,
    )
    assert sorted(snap.special_files(runner, image)) == ["dev/console", "dev/null"]
    snap.extract(runner, image, tmp_path / "out")
    assert not (tmp_path / "out/dev/null").exists()
    assert (tmp_path / "out/dev/ordinary").read_text() == "kept\n"
    # A special file anywhere else is not expected in a snap.
    odd = tmp_path / "odd.snap"
    subprocess.run(
        [
            "mksquashfs",
            str(source),
            str(odd),
            "-noappend",
            "-quiet",
            "-p",
            "queue i 644 root root f",
        ],
        check=True,
        capture_output=True,
    )
    with pytest.raises(ValueError, match="outside /dev"):
        snap.extract(runner, odd, tmp_path / "odd")
    # Any error unsquashfs reports stops the extraction.
    broken = tmp_path / "broken.snap"
    broken.write_bytes(b"hsqs" + bytes(4092))
    with pytest.raises((CommandError, ValueError)):
        snap.extract(runner, broken, tmp_path / "broken")


@needs_squashfs
def test_a_wrong_or_incomplete_exclusion_list_never_extracts_wrongly(tmp_path, monkeypatch):
    from multipak.process import CommandError, Runner

    runner = Runner(threading.Event(), lambda _line: None)
    source = tmp_path / "source"
    (source / "dev").mkdir(parents=True)
    (source / "meta").mkdir()
    (source / "meta/snap.yaml").write_text("name: core26\ntype: base\n")
    image = tmp_path / "base.snap"
    devices = ["-p", "dev/null c 666 root root 1 3", "-p", "dev/zero c 666 root root 1 5"]
    subprocess.run(
        ["mksquashfs", str(source), str(image), "-noappend", "-quiet", *devices],
        check=True,
        capture_output=True,
    )
    (source / "meta/kept").write_text("kept\n")
    subprocess.run(
        ["mksquashfs", str(source), str(image), "-noappend", "-quiet", *devices],
        check=True,
        capture_output=True,
    )
    # A name that is not in the image never leaves out anything else: newer unsquashfs
    # stops (-match), 4.7.5 extracts everything apart from the devices.
    listed = ["dev/null", "dev/zero", "dev/missing"]
    monkeypatch.setattr(snap, "listing", lambda _runner, _path: (listed, 0))
    try:
        snap.extract(runner, image, tmp_path / "wrong")
    except CommandError:
        assert not (tmp_path / "wrong/meta/kept").exists()
    else:
        assert (tmp_path / "wrong/meta/kept").read_text() == "kept\n"
        assert not (tmp_path / "wrong/dev/null").exists()
    # A device left off the list cannot be created and fails the extraction as well.
    monkeypatch.setattr(snap, "listing", lambda _runner, _path: (["dev/null"], 0))
    with pytest.raises(CommandError):
        snap.extract(runner, image, tmp_path / "incomplete")


def test_the_base_is_not_listed_as_a_dependency():
    from multipak.kirigami.main import Welcome
    from multipak.models import Package

    def welcome(text, missing):
        package = Package(Path("app.snap"), "snap", "app", "1", "amd64", snap=snap_meta.parse(text))
        result = Welcome(package=package)
        result.set_snap_details("", missing)
        return result

    alone = welcome("name: hello\nbase: core\napps:\n  hello:\n    command: hello\n", ["core"])
    assert alone.snapRequirementsText == ""
    assert "16.04 (core)" in alone.snapEnvironmentExplanation
    graphical = welcome(
        "name: game\nbase: core22\napps:\n  game:\n    command: game\n"
        "plugs:\n  gnome:\n    interface: content\n    target: $SNAP/gnome-platform\n"
        "    default-provider: gnome-42-2204\n",
        ["core22", "gnome-42-2204"],
    )
    assert graphical.snapRequirementsText == "• gnome-42-2204"
    assert "core22" not in graphical.snapRequirementsText


@needs_squashfs
def test_downloading_dependencies_reports_how_far_it_got(store, local_store, monkeypatch):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    copy = snap_store.download

    def download(release, target, progress=lambda *_: None, **kwargs):
        progress(0, 200)
        progress(100, 200)
        copy(release, target, progress=progress, **kwargs)
        progress(200, 200)

    monkeypatch.setattr(snap_store, "download", download)
    engine = Engine(store, threading.Event())
    reported = []
    engine.progress = lambda value, text: reported.append((value, text))
    tx = engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    assert tx.status == "installed"
    values = [v for v, text in reported if "Downloading" in text or "Preparing" in text]
    # Two dependencies, each with its share between 30 and 80, never indeterminate.
    assert values and -1 not in values
    assert values == sorted(values) and 30 <= values[0] and values[-1] <= 80
    assert len(set(values)) > 3


@needs_squashfs
def test_a_snap_is_installed_only_once(store, local_store, monkeypatch):
    from multipak.engine import Engine
    from multipak.kirigami import live
    from multipak.metadata import inspect_package

    engine = Engine(store, threading.Event())
    package = inspect_package(local_store / "hello-multipak.snap", engine.runner)
    tx = engine.install_snap(package)
    assert snap.installed_snap(store, "hello-multipak").id == tx.id
    with pytest.raises(ValueError, match="already installed"):
        engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    assert [t.id for t in store.transactions()] == [tx.id]
    # By name, nothing is downloaded again.
    monkeypatch.setattr(snap_store, "release", lambda *_a, **_k: pytest.fail("downloaded"))
    with pytest.raises(ValueError, match="already installed"):
        live.download_snap(engine, "hello-multipak")
    engine.cleanup(tx)
    assert snap.installed_snap(store, "hello-multipak") is None


@needs_squashfs
def test_uninstalling_moves_the_apps_data_to_the_trash(store, local_store, monkeypatch, tmp_path):
    from urllib.parse import unquote

    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    engine = Engine(store, threading.Event())
    for attempt in (1, 2):
        tx = engine.install_snap(
            inspect_package(local_store / "hello-multipak.snap", engine.runner)
        )
        data = home / "snap/hello-multipak/x1"
        data.mkdir(parents=True)
        (data / "settings").write_text(f"attempt {attempt}\n")
        engine.cleanup(tx)
        assert not (home / "snap/hello-multipak").exists()
    trash = home / ".local/share/Trash"
    first, second = trash / "files/hello-multipak", trash / "files/hello-multipak.2"
    assert (first / "x1/settings").read_text() == "attempt 1\n"
    assert (second / "x1/settings").read_text() == "attempt 2\n"
    info = (trash / "info/hello-multipak.trashinfo").read_text()
    assert unquote(info.split("Path=")[1].splitlines()[0]) == str(home / "snap/hello-multipak")
    # A link in place of the folder is left alone, never followed.
    tx = engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (home / "snap/hello-multipak").symlink_to(elsewhere)
    engine.cleanup(tx)
    assert elsewhere.is_dir() and (home / "snap/hello-multipak").is_symlink()


@needs_squashfs
def test_metadata_behind_a_linked_folder_is_not_read(tmp_path):
    root = tmp_path / "root"
    (root / "real/gui").mkdir(parents=True)
    (root / "real/gui/app.desktop").write_text("[Desktop Entry]\nExec=app\n")
    (root / "real/snap.yaml").write_text("name: a\n")
    (root / "meta").symlink_to("real")
    assert not snap.regular_file(root, "meta/snap.yaml")
    with pytest.raises(ValueError):
        snap.read_metadata(root, "meta/snap.yaml")
    (root / "meta").unlink()
    (root / "meta").mkdir()
    (root / "meta/snap.yaml").write_text("name: a\n")
    (root / "meta/gui").symlink_to("../real/gui")
    assert snap.read_metadata(root, "meta/snap.yaml") == "name: a\n"
    info = snap_meta.parse("name: a\napps:\n  app:\n    command: app\n")
    tx = Transaction("t1", "", "", "a", "1", "snap", "", method="snap", snap_revision="x1")

    class Store:
        def launcher(self, _tx, name):
            return tmp_path / name

        def save(self, _tx):
            pass

    snap._desktops(Store(), tx, info, root)
    assert tx.launchers == []  # A linked meta/gui is never read.


@needs_squashfs
def test_named_icons_are_shown_to_the_desktop_and_removed_with_the_snap(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "hello-multipak.snap", engine.runner))
    icons = store.applications.parent / "icons"
    exported = sorted(str(p.relative_to(icons)) for p in icons.rglob("*") if p.is_file())
    assert exported == [
        "hicolor/48x48/apps/snap.hello-multipak.hello.png",
        "hicolor/scalable/apps/snap.hello-multipak.hello.svg",
    ]
    engine.cleanup(tx)
    assert not [p for p in icons.rglob("*") if p.is_file()]


def test_downloads_and_extractions_check_the_free_space_first(tmp_path, monkeypatch):
    from collections import namedtuple

    from multipak import storage
    from multipak.storage import InsufficientSpace

    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(storage.shutil, "disk_usage", lambda _p: usage(10, 10, 1024**2))
    release = snap_store.Release(
        "big", "1", "1", "https://e.invalid/big", "0" * 96, 5 * 1024**3, "", ""
    )
    with pytest.raises(InsufficientSpace, match="5120 MB are needed"):
        snap_store.download(release, tmp_path / "big.snap", opener=object())
    assert not list(tmp_path.iterdir())


@needs_squashfs
def test_extraction_needs_room_for_the_whole_snap(tmp_path, monkeypatch):
    from collections import namedtuple

    from multipak import storage
    from multipak.process import Runner
    from multipak.storage import InsufficientSpace

    runner = Runner(threading.Event(), lambda _line: None)
    source = tmp_path / "source"
    (source / "meta").mkdir(parents=True)
    (source / "meta/snap.yaml").write_text("name: a\n")
    (source / "data").write_bytes(b"x" * 3 * 1024**2)
    image = tmp_path / "a.snap"
    subprocess.run(
        ["mksquashfs", str(source), str(image), "-noappend", "-quiet"],
        check=True,
        capture_output=True,
    )
    special, size = snap.listing(runner, image)
    assert special == [] and size >= 3 * 1024**2
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(storage.shutil, "disk_usage", lambda _p: usage(10, 10, 1024**2))
    with pytest.raises(InsufficientSpace):
        snap.extract(runner, image, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_requests_from_a_running_snap_wait_for_another_installation(store):
    held = threading.Event()
    release = threading.Event()

    def other_installation():
        with store.lock():
            held.set()
            release.wait(5)

    thread = threading.Thread(target=other_installation)
    thread.start()
    held.wait(5)
    # An installation started now still fails at once, as before.
    with pytest.raises(RuntimeError, match="already in progress"):
        with store.lock():
            pass
    threading.Timer(0.6, release.set).start()
    started = time.monotonic()
    with store.lock(wait=10):
        assert time.monotonic() - started >= 0.5
    thread.join()


def test_the_review_offers_the_store_channels(store, monkeypatch):
    pytest.importorskip("PySide6")
    from types import SimpleNamespace

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from multipak.kirigami.live import LiveInstaller

    QCoreApplication.instance() or QApplication([])
    installer = LiveInstaller("snap://firefox", store=store)
    installer.package = SimpleNamespace(
        snap_channels=(("latest/stable", "160.0-1"), ("latest/edge", "162.0a1")),
        snap_channel="latest/stable",
    )
    assert [item["label"] for item in installer.snapChannels] == [
        "latest/stable · 160.0-1",
        "latest/edge · 162.0a1",
    ]
    assert installer.snapChannelIndex == 0
    asked = []
    monkeypatch.setattr(
        installer, "_run", lambda operation, handler, mode: asked.append((installer.path, mode))
    )
    installer.chooseSnapChannel("latest/stable")  # The one shown: nothing to do.
    installer.chooseSnapChannel("esr/stable")  # Not published: ignored.
    assert asked == []
    # Another channel: downloaded on the review page itself, not from the start.
    installer.chooseSnapChannel("latest/edge")
    ((path, mode),) = asked
    assert (path, path.channel, mode) == ("firefox", "latest/edge", "channel")
    assert installer._channel_previous == "firefox"


def test_a_snap_downloaded_before_is_not_downloaded_again(tmp_path):
    payload = b"hsqs" + b"x" * 100
    opener = Opener(
        {
            snap_store.API + "hello": store_reply(payload),
            "https://api.snapcraft.io/download/hello_42.snap": payload,
        }
    )
    release = snap_store.release("hello", opener=opener, arch="amd64")
    target = snap_store.download(release, tmp_path / "hello_42.snap", opener=opener)
    asked = len(opener.requests)
    assert snap_store.download(release, target, opener=opener) == target
    assert len(opener.requests) == asked  # Kept: the same revision of another channel.
    target.write_bytes(b"hsqs" + b"y" * 100)  # Changed since: fetched again.
    snap_store.download(release, target, opener=opener)
    assert target.read_bytes() == payload and len(opener.requests) == asked + 1


def test_the_launcher_runs_an_app_as_administrator_only_with_its_option(monkeypatch, capsys):
    import sys

    from multipak.snap import launcher as snap_launcher

    calls = []
    monkeypatch.setattr(
        snap_launcher,
        "launch",
        lambda tx, app, args, **options: calls.append((tx, app, args, options)) or 7,
    )
    monkeypatch.setattr(
        sys, "argv", ["multipak-snap", "--", "--admin", "t" * 32, "occ", "status", "-v"]
    )
    assert snap_launcher.main() == 7
    assert calls == [("t" * 32, "occ", ["status", "-v"], {"admin": True})]
    assert "root inside the snap's sandbox, never on your computer" in capsys.readouterr().err
    for wrong in (["--admin"], ["--admin", "t" * 32], ["--admin", "--x", "occ"]):
        monkeypatch.setattr(sys, "argv", ["multipak-snap", *wrong])
        assert snap_launcher.main() == 2
    monkeypatch.setattr(sys, "argv", ["multipak-snap", "t" * 32, "occ", "status"])
    assert snap_launcher.main() == 7
    assert calls[-1] == ("t" * 32, "occ", ["status"], {})
    assert len(calls) == 2


def test_a_failed_installation_does_not_block_the_next_one(tmp_path):
    # A download that failed (or a closed process) left the snap's record behind:
    # opening the snap again must not say it is already installed.
    from multipak.models import Transaction
    from multipak.store import Store

    store = Store(tmp_path / "data", tmp_path / "applications")

    def record(identifier, status):
        tx = Transaction(
            identifier * 32,
            "",
            "",
            "hello-world",
            "6.4",
            "snap",
            "",
            method="snap",
            status=status,
            snap_name="hello-world",
        )
        store.save(tx)
        return tx

    failed = record("a", "failed")
    assert snap.installed_snap(store, "hello-world") is None
    cleaned = []

    class FakeEngine:
        def __init__(self):
            self.store = store

        def cleanup(self, tx):
            cleaned.append(tx.id)

    snap._clean_leftovers(FakeEngine(), "hello-world")
    assert cleaned == [failed.id]
    # An installed snap, or one whose removal must be finished, still blocks.
    for status in ("installed", "cleanup_failed"):
        held = record("b", status)
        assert snap.installed_snap(store, "hello-world").id == held.id
