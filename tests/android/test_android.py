# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import configparser
import itertools
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from support.android import FakeRunner as FakeRunner
from support.android import initialization_args as initialization_args
from support.android import make_apk as make_apk
from support.android import manifest as manifest
from support.android import setup as setup

from multipak.android import backend as android
from multipak.android import initializer as android_initializer
from multipak.android.apk import inspect_apk, manifest_elements
from multipak.metadata import inspect_package, package_kind
from multipak.process import Cancelled, CommandError


@pytest.mark.parametrize("utf8", [True, False])
def test_binary_manifest_metadata_uses_content_not_extension(tmp_path, utf8):
    path = make_apk(tmp_path / "renamed.rpm", utf8=utf8, abis=("arm64-v8a", "x86_64"))
    package = inspect_package(path, None)
    assert package_kind(path) == "android"
    assert (package.name, package.version, package.desktop_entry) == (
        "Demo Android",
        "2.4",
        "org.example.demo",
    )
    assert package.architecture == "arm64-v8a,x86_64"
    assert package.android_min_sdk == 23 and package.android_version_code == 24


@pytest.mark.parametrize(
    "package_id", ["org.example;touch", "org.example\nExec=evil", "../escape", "org..example"]
)
def test_reject_invalid_package_identifiers(tmp_path, package_id):
    with pytest.raises(ValueError, match="Invalid Android package ID"):
        inspect_apk(make_apk(tmp_path / "bad.apk", package_id=package_id))


def test_split_apk_and_plain_zip_are_not_installable(tmp_path):
    with pytest.raises(ValueError, match="complete APK"):
        inspect_apk(make_apk(tmp_path / "split.apk", split=True))
    path = tmp_path / "archive.apk"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("unrelated.txt", "not an Android application")
    with pytest.raises(ValueError, match="Android package"):
        package_kind(path)


def test_duplicate_and_oversized_manifest_are_rejected(tmp_path):
    path = make_apk(tmp_path / "duplicate.apk")
    with zipfile.ZipFile(path, "a") as archive, pytest.warns(UserWarning):
        archive.writestr("AndroidManifest.xml", manifest())
    with pytest.raises(ValueError, match="duplicate"):
        inspect_apk(path)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("AndroidManifest.xml", b"\0" * (4 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="oversized"):
        inspect_apk(path)


@pytest.mark.parametrize("offset", [4, 12, 24, 36, 60])
def test_truncated_manifest_chunks_are_rejected(offset):
    data = manifest()
    with pytest.raises(ValueError):
        manifest_elements(data[:-offset])


def test_install_and_remove_keeps_shared_android_and_other_apps(setup, monkeypatch):
    engine, apk = setup
    engine.runner.installed.add("org.example.other")
    original = apk.read_bytes()
    tx = engine.install_android(inspect_apk(apk))
    assert tx.method == "waydroid" and tx.status == "installed" and tx.android_package_owned
    desktop = engine.store.launcher(tx, tx.launchers[0])
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(desktop)
    assert parser["Desktop Entry"]["Exec"].endswith('app launch "org.example.demo"')
    assert "show-full-ui" not in str(engine.runner.calls)
    assert "init" not in str(engine.runner.calls)
    assert str(apk) not in str(engine.runner.calls)  # Install the retained snapshot.
    runner = engine.runner
    monkeypatch.setattr(android, "Runner", lambda *_: runner)
    engine.cleanup(tx)
    assert runner.installed == {"org.example.other"}
    assert not desktop.exists() and engine.store.transactions() == []
    assert apk.read_bytes() == original
    assert not any("reset" in call or "stop" in call for call in runner.calls)


def test_first_install_initializes_android_and_starts_a_background_session(setup):
    engine, apk = setup
    engine.runner = FakeRunner(initialized=False, running=False)
    engine.install_android(inspect_apk(apk))
    init = [
        args for args in engine.runner.calls if args[:3] == ["pkexec", android.WAYDROID, "init"]
    ]
    assert len(init) == 1
    assert init[0][-6:] == [
        "-c",
        android_initializer.SYSTEM_CHANNEL,
        "-v",
        android_initializer.VENDOR_CHANNEL,
        "-r",
        "lineage",
    ]
    assert ["systemctl", "--user", "reset-failed", android.SESSION_UNIT] not in engine.runner.calls
    session = next(call for call in engine.runner.calls if call[0] == "systemd-run")
    assert session[-3:] == [android.WAYDROID, "session", "start"]
    assert "--setenv=WAYLAND_DISPLAY=wayland-0" in session


@pytest.mark.parametrize("message", ["Authorization denied", "Failed to get system OTA channel"])
def test_other_initialization_errors_do_not_change_channels_or_retry(setup, message):
    engine, apk = setup
    runner = engine.runner = FakeRunner(initialized=False, running=False)
    original = runner.run
    first = [
        "pkexec",
        android.WAYDROID,
        *android_initializer.initialization_arguments(
            ["init", "-s", "VANILLA"], Path("/nonexistent-multipak-test-channels.cfg")
        ),
    ]

    def run(argv, **kwargs):
        if initialization_args(argv) == first:
            runner.calls.append(first)
            raise CommandError(argv, 1, message)
        return original(argv, **kwargs)

    runner.run = run
    with pytest.raises(RuntimeError, match=message):
        engine.install_android(inspect_apk(apk))
    assert [args for args in runner.calls if args[:3] == first[:3]] == [first]
    assert not runner.running and not runner.initialized
    assert not engine.tx.android_package_owned


def test_interrupted_initialization_with_config_but_no_rootfs_is_prepared_again(setup):
    engine, apk = setup
    engine.runner.rootfs = False
    assert engine.install_android(inspect_apk(apk)).status == "installed"
    assert any(args[:3] == ["pkexec", android.WAYDROID, "init"] for args in engine.runner.calls)


def test_failed_existing_session_unit_is_reset_before_restart(setup):
    engine, apk = setup
    runner = engine.runner = FakeRunner(running=False)
    original = runner.run

    def run(argv, **kwargs):
        if argv == ["systemctl", "--user", "is-active", android.SESSION_UNIT]:
            runner.calls.append(argv)
            return "failed\n"
        return original(argv, **kwargs)

    runner.run = run
    assert engine.install_android(inspect_apk(apk)).status == "installed"
    reset = ["systemctl", "--user", "reset-failed", android.SESSION_UNIT]
    assert runner.calls.count(reset) == 1
    start = next(i for i, argv in enumerate(runner.calls) if argv[0] == "systemd-run")
    assert runner.calls.index(reset) < start


def test_readiness_waits_for_android_platform_and_reports_waiting(setup):
    engine, _ = setup
    runner = engine.runner
    original = runner.run
    attempts, updates = [], []

    def run(argv, **kwargs):
        if argv == [android.WAYDROID, "app", "list"] and not attempts:
            attempts.append(argv)
            return "Failed to get service waydroidplatform, trying again...\n"
        return original(argv, **kwargs)

    runner.run = run
    assert android.Waydroid(runner).ready(lambda *args: updates.append(args)) is True
    assert (-1, "Waiting for Android to finish starting…") in updates
    assert len(attempts) == 1
    assert [android.WAYDROID, "app", "list"] in runner.calls


def test_platform_startup_warning_is_recovered_when_app_list_follows(setup):
    engine, _ = setup
    engine.runner.run = lambda *_args, **_kwargs: (
        "Failed to get service waydroidplatform, trying again...\n"
        "Name: Demo\npackageName: org.example.demo\n"
    )
    assert android.Waydroid(engine.runner).apps() == {"org.example.demo": "Demo"}


def test_preexisting_application_is_never_claimed_or_removed(setup, monkeypatch):
    engine, apk = setup
    engine.runner.installed.add("org.example.demo")
    with pytest.raises(RuntimeError, match="already installed"):
        engine.install_android(inspect_apk(apk))
    tx = engine.store.transactions()[0]
    assert tx.android_package_owned is False
    monkeypatch.setattr(android, "Runner", lambda *_: pytest.fail("Do not touch Android"))
    engine.cleanup(tx)
    assert "org.example.demo" in engine.runner.installed
    assert not any(call[1:3] == ["app", "install"] for call in engine.runner.calls)


def test_zero_exit_with_error_output_is_not_success(setup):
    engine, apk = setup
    engine.runner.install_error = True
    with pytest.raises(RuntimeError, match="could not complete"):
        engine.install_android(inspect_apk(apk))
    assert engine.tx.status == "failed"
    assert engine.tx.launchers == []


def test_no_success_without_confirmed_installation(setup, monkeypatch):
    engine, apk = setup
    engine.runner.fail_install = True
    # time is shared with other modules that also read the clock: each reading is
    # 100 seconds after the previous one, past any deadline set at the one before.
    ticks = itertools.count(0, 100)
    monkeypatch.setattr(android.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(android.Waydroid, "ready", lambda *_: None)
    with pytest.raises(RuntimeError, match="did not confirm"):
        engine.install_android(inspect_apk(apk))
    assert engine.tx.status == "failed" and not engine.tx.launchers


def test_retry_validates_retained_package_hash(setup):
    engine, apk = setup
    engine.runner.install_error = True
    with pytest.raises(RuntimeError):
        engine.install_android(inspect_apk(apk))
    tx = engine.tx
    staged = engine.store.directory(tx.id) / "package.apk"
    staged.write_bytes(staged.read_bytes() + b"changed")
    before = len(engine.runner.calls)
    with pytest.raises(RuntimeError, match="incomplete or has changed"):
        engine.retry(tx)
    assert len(engine.runner.calls) == before


def test_retry_after_successful_install_does_not_install_again(setup):
    engine, apk = setup
    tx = engine.install_android(inspect_apk(apk))
    engine.retry(tx)
    assert sum(call[1:3] == ["app", "install"] for call in engine.runner.calls) == 1


def test_reuses_waydroid_desktop_without_overwriting_it(setup):
    engine, apk = setup
    desktop = engine.store.applications / "waydroid.org.example.demo.desktop"
    content = (
        "[Desktop Entry]\nType=Application\nName=Existing shortcut\n"
        "Exec=/usr/bin/waydroid app launch org.example.demo\n"
    )
    desktop.write_text(content)
    tx = engine.install_android(inspect_apk(apk))
    assert not tx.launchers
    assert desktop.read_text() == content
    assert len(list(engine.store.applications.glob("*.desktop"))) == 1


@pytest.mark.parametrize("abis", ["arm64-v8a", "armeabi-v7a"])
def test_arm_apk_requires_matching_android_abi(setup, abis):
    engine, apk = setup
    package = replace(inspect_apk(apk), architecture=abis)
    with pytest.raises(RuntimeError, match="translation layer"):
        android.Waydroid(engine.runner).compatible(package)
    engine.runner.abis += "," + abis
    android.Waydroid(engine.runner).compatible(package)


def test_cancelled_install_does_not_start_android(setup):
    engine, apk = setup
    engine.cancelled.set()
    with pytest.raises(Cancelled):
        engine.install_android(inspect_apk(apk))
    assert not engine.runner.calls


def test_cleanup_failure_keeps_journal_for_retry(setup, monkeypatch):
    engine, apk = setup
    tx = engine.install_android(inspect_apk(apk))
    runner = engine.runner
    monkeypatch.setattr(android, "Runner", lambda *_: runner)
    monkeypatch.setattr(
        android.Waydroid,
        "privileged",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("Authorization denied")),
    )
    with pytest.raises(RuntimeError, match="Authorization denied"):
        engine.cleanup(tx)
    assert engine.store.transactions()[0].status == "cleanup_failed"
    assert engine.store.launcher(tx, tx.launchers[0]).exists()


def test_missing_wayland_does_not_initialize_android(setup, monkeypatch):
    engine, _ = setup
    monkeypatch.delenv("WAYLAND_DISPLAY")
    with pytest.raises(RuntimeError, match="Wayland"):
        android.Waydroid(engine.runner).ready()
    assert not engine.runner.calls


def test_cleanup_does_not_recreate_a_manually_removed_android_environment(setup, monkeypatch):
    engine, apk = setup
    tx = engine.install_android(inspect_apk(apk))
    runner = FakeRunner(initialized=False)
    monkeypatch.setattr(android, "Runner", lambda *_: runner)
    engine.cleanup(tx)
    assert engine.store.transactions() == []
    assert not any(call[0] == "pkexec" for call in runner.calls)


def test_app_name_containing_error_does_not_look_like_a_waydroid_failure(setup):
    engine, _ = setup
    engine.runner.run = lambda *_args, **_kwargs: (
        "Name: ERROR Demo\npackageName: org.example.demo\ncategories:\n"
    )
    assert android.Waydroid(engine.runner).apps() == {"org.example.demo": "ERROR Demo"}


def test_cleanup_ignores_stale_waydroid_app_list(setup, monkeypatch):
    engine, apk = setup
    tx = engine.install_android(inspect_apk(apk))
    runner = engine.runner
    # The APK was already removed, while Waydroid still advertises its retained data.
    runner.installed.clear()
    monkeypatch.setattr(android, "Runner", lambda *_: runner)
    monkeypatch.setattr(android.Waydroid, "apps", lambda _: {tx.android_package_id: "Stale app"})
    engine.cleanup(tx)
    assert not engine.store.transactions()
    assert not engine.store.launcher(tx, tx.launchers[0]).exists()
    assert any(android.REMOVE_ANDROID in call for call in runner.calls)


def test_cleanup_requires_package_manager_confirmation(setup, monkeypatch):
    engine, apk = setup
    tx = engine.install_android(inspect_apk(apk))
    monkeypatch.setattr(android, "Runner", lambda *_: engine.runner)
    monkeypatch.setattr(android.Waydroid, "privileged", lambda *a, **kw: "Success\n")
    with pytest.raises(RuntimeError, match="confirm"):
        engine.cleanup(tx)
    assert engine.store.transactions()[0].status == "cleanup_failed"
    assert engine.store.launcher(tx, tx.launchers[0]).exists()
