# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import threading
import zipfile

import pytest

from multipak.android import backend as android
from multipak.engine import Engine
from support.android import FakeRunner, initialization_args, make_apk


def bundle(tmp_path, *, additions=(), base_options=None):
    path = tmp_path / "application.apkm"
    base = make_apk(tmp_path / "base.apk", **(base_options or {}))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(base, "base.apk")
        for index, (member, options) in enumerate(additions):
            part = make_apk(tmp_path / f"split-{index}.apk", **options)
            archive.writestr(member, part.read_bytes())
        archive.writestr("info.json", '{"app_name":"untrusted label"}')
    return path


def multi_bundle(tmp_path):
    return bundle(
        tmp_path,
        additions=(
            (
                "split.x86.apk",
                {"split": "config.x86", "abis": ("x86",), "split_types": "base__abi"},
            ),
            (
                "split.arm64.apk",
                {"split": "config.arm64_v8a", "abis": ("arm64-v8a",), "split_types": "base__abi"},
            ),
            ("split.hdpi.apk", {"split": "config.hdpi", "split_types": "base__density"}),
            ("split.xxhdpi.apk", {"split": "config.xxhdpi", "split_types": "base__density"}),
            ("assets.apk", {"split": "UnityDataAssetPack", "feature": True}),
            ("locale.apk", {"split": "config.pt"}),
        ),
        base_options={"required_types": "base__abi,base__density"},
    )


class BundleRunner(FakeRunner):
    def run(self, argv, **kwargs):
        argv = initialization_args(argv)
        if argv[:5] == ["pkexec", android.WAYDROID, "shell", "--", "wm"]:
            self.calls.append(argv)
            return "Physical density: 320\nOverride density: 480\n"
        if (
            argv[:6] == ["pkexec", android.WAYDROID, "shell", "--", "sh", "-c"]
            and android.SPLIT_INSTALL in argv
        ):
            self.calls.append(argv)
            if self.fail_install:
                return "Failure [INSTALL_FAILED_INVALID_APK]\n"
            self.installed.add("org.example.demo")
            return "Success\nMULTIPAK_SPLITS_INSTALLED\n"
        return super().run(argv, **kwargs)


@pytest.fixture
def setup_bundle(store, tmp_path, monkeypatch):
    monkeypatch.setattr(android.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(android.host, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(
        android.host, "directories", lambda: (tmp_path / "data", tmp_path / "config")
    )
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    engine = Engine(store, threading.Event())
    engine.runner = BundleRunner()
    monkeypatch.setattr(android, "Runner", lambda *_: engine.runner)
    return engine, multi_bundle(tmp_path)
