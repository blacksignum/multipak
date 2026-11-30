# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import json
import struct
import threading
import zipfile
from pathlib import Path

import pytest

from multipak.android import backend as android
from multipak.android import initializer as android_initializer
from multipak.android.apk import ANDROID_NS, NO_INDEX
from multipak.engine import Engine
from multipak.process import CommandError


def manifest(
    *,
    package_id="org.example.demo",
    abis=(),
    split=False,
    utf8=True,
    feature=False,
    target="",
    required_types="",
    split_types="",
    dependency="",
    code=24,
    sdk=23,
    target_sdk=0,
):
    """Minimal binary Android XML with typed attributes and a launcher activity."""
    strings = [
        ANDROID_NS,
        "manifest",
        "package",
        package_id,
        "versionCode",
        "versionName",
        "2.4",
        "uses-sdk",
        "minSdkVersion",
        "targetSdkVersion",
        "application",
        "label",
        "Demo Android",
        "split",
        "config.en",
        "activity",
        "intent-filter",
        "action",
        "category",
        "name",
        "android.intent.action.MAIN",
        "android.intent.category.LAUNCHER",
        "isFeatureSplit",
        "configForSplit",
        "requiredSplitTypes",
        "splitTypes",
        "uses-split",
    ]
    for value in (split, target, required_types, split_types, dependency):
        if isinstance(value, str) and value and value not in strings:
            strings.append(value)
    blob, offsets = bytearray(), []
    for value in strings:
        offsets.append(len(blob))
        raw = value.encode("utf-8" if utf8 else "utf-16-le")
        if utf8:
            blob.extend(bytes([len(value), len(raw)]) + raw + b"\0")
        else:
            blob.extend(struct.pack("<H", len(value)) + raw + b"\0\0")
    start = 28 + 4 * len(strings)
    pool = struct.pack(
        "<HH6I", 1, 28, start + len(blob), len(strings), 0, 0x100 if utf8 else 0, start, 0
    )
    pool += struct.pack(f"<{len(strings)}I", *offsets) + blob

    def attr(name, value, kind=3, namespace=ANDROID_NS):
        return struct.pack(
            "<IIIHBBI",
            strings.index(namespace) if namespace else NO_INDEX,
            strings.index(name),
            NO_INDEX,
            8,
            0,
            kind,
            strings.index(value) if kind == 3 else value,
        )

    def begin(name, attributes=b""):
        return (
            struct.pack("<HHIII", 0x102, 16, 36 + len(attributes), 1, NO_INDEX)
            + struct.pack(
                "<II6H", NO_INDEX, strings.index(name), 20, 20, len(attributes) // 20, 0, 0, 0
            )
            + attributes
        )

    def end(name):
        return struct.pack("<HHIIIII", 0x103, 16, 24, 1, NO_INDEX, NO_INDEX, strings.index(name))

    attrs = (
        attr("package", package_id, namespace=None)
        + attr("versionCode", code, 0x10)
        + attr("versionName", "2.4")
    )
    if split:
        attrs += attr("split", split if isinstance(split, str) else "config.en", namespace=None)
    if feature:
        attrs += attr("isFeatureSplit", 1, 0x12)
    if target:
        attrs += attr("configForSplit", target, namespace=None)
    for key, value in (("requiredSplitTypes", required_types), ("splitTypes", split_types)):
        if value:
            attrs += attr(key, value)
    body = (
        pool
        + begin("manifest", attrs)
        + begin(
            "uses-sdk",
            attr("minSdkVersion", sdk, 0x10)
            + (attr("targetSdkVersion", target_sdk, 0x10) if target_sdk else b""),
        )
        + end("uses-sdk")
        + (begin("uses-split", attr("name", dependency)) + end("uses-split") if dependency else b"")
        + begin("application", attr("label", "Demo Android"))
        + begin("activity")
        + begin("intent-filter")
        + begin("action", attr("name", "android.intent.action.MAIN"))
        + end("action")
        + begin("category", attr("name", "android.intent.category.LAUNCHER"))
        + end("category")
        + end("intent-filter")
        + end("activity")
        + end("application")
        + end("manifest")
    )
    return struct.pack("<HHI", 3, 8, 8 + len(body)) + body


def make_apk(path, *, abis=(), **kwargs):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("AndroidManifest.xml", manifest(**kwargs))
        archive.writestr("classes.dex", b"dex\n035\0not executable fixture")
        for abi in abis:
            archive.writestr(f"lib/{abi}/libdemo.so", b"not executed")
    return path


def initialization_args(argv):
    from multipak.system.privileged import HELPER

    if argv[:3] == ["pkexec", HELPER, "initialize"]:
        assert Path(argv[3]).is_file()
        return [
            "pkexec",
            android.WAYDROID,
            *android_initializer.initialization_arguments(
                argv[4:], channels_file=Path("/nonexistent-multipak-test-channels.cfg")
            ),
        ]
    if argv[:4] == ["pkexec", HELPER, "waydroid", "personal"]:
        return ["pkexec", android.WAYDROID, *argv[4:]]
    return argv


class FakeRunner:
    def __init__(
        self, *, initialized=True, running=True, apps=(), fail_install=False, install_error=False
    ):
        self.cancelled = threading.Event()
        self.defer_cancellation = False
        self.initialized, self.running = initialized, running
        self.rootfs = initialized
        self.installed = set(apps)
        self.calls = []
        self.fail_install, self.install_error = fail_install, install_error
        self.sdk, self.abis = "33", "x86_64,x86"

    def run(self, argv, **kwargs):
        from multipak.system.privileged import MANIFEST

        if argv == ["cat", MANIFEST]:
            digest = (
                (Path(android.__file__).parents[1] / "assets" / "privileged.sha256")
                .read_text()
                .strip()
            )
            return json.dumps({"bundle_sha256": digest})
        argv = initialization_args(argv)
        self.calls.append(argv)
        if argv == ["test", "-s", android.CONFIG]:
            if not self.initialized:
                raise CommandError(argv, 1, "")
            return ""
        if argv == ["test", "-d", android.ROOTFS]:
            if not self.rootfs:
                raise CommandError(argv, 1, "")
            return ""
        if argv[:3] == ["pkexec", android.WAYDROID, "init"]:
            self.initialized = self.rootfs = True
            return ""
        if argv[:2] == ["pkexec", "/usr/bin/restorecon"]:
            return ""
        if argv[:2] == ["systemctl", "is-active"]:
            return "active\n"
        if argv[0] == "systemd-run":
            self.running = True
            return ""
        if argv[0] == "systemctl":
            return ""
        if argv[0] == "pkexec" and android.REMOVE_ANDROID in argv:
            assert 'pm uninstall -k "$package"' in android.REMOVE_ANDROID
            self.installed.discard(argv[-1])
            return "Success\nMULTIPAK_ANDROID_PACKAGE_REMOVED\n"
        assert argv[0] == android.WAYDROID, argv
        if argv[1:] == ["status"]:
            return (
                "Session:\tRUNNING\nContainer:\tRUNNING\n"
                if self.running
                else "Session:\tSTOPPED\n"
            )
        if argv[1:3] == ["prop", "get"]:
            return self.sdk if argv[3] == "ro.build.version.sdk" else self.abis
        if argv[1:3] == ["prop", "set"]:
            return ""
        if argv[1:] == ["app", "list"]:
            return "".join(
                f"Name: Demo\npackageName: {name}\ncategories:\n" for name in self.installed
            )
        if argv[1:3] == ["app", "install"]:
            if self.install_error:
                return "[ERROR] Failed to access IPlatform service\n"
            if not self.fail_install:
                self.installed.add("org.example.demo")
            return ""
        raise AssertionError(argv)


@pytest.fixture
def setup(store, tmp_path, monkeypatch):
    monkeypatch.setattr(android.host, "is_flatpak", lambda: False)
    monkeypatch.setattr(android.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(android.host, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    engine = Engine(store, threading.Event())
    engine.preflight = lambda: pytest.fail("Android must not require Podman or Distrobox")
    engine.runner = FakeRunner()
    apk = make_apk(tmp_path / "a package; $(never execute).rpm")
    return engine, apk
