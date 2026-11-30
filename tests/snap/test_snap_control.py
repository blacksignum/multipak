# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import os
import subprocess
import threading
import time
from pathlib import Path

import pytest
from support.snap import FIREFOX_PLUGS as FIREFOX_PLUGS
from support.snap import needs_squashfs as needs_squashfs

from multipak.snap import backend as snap
from multipak.snap import meta as snap_meta


def test_snapctl_keeps_configuration_like_snapd(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n    plugs: [home]\n")
    state = snap_ctl.State(tmp_path / "state")

    def call(*arguments):
        return snap_ctl.answer(list(arguments), info, state)

    assert call("set", "name=Ana", "port=8080", "theme.dark=true") == (0, "")
    assert call("get", "name") == (0, "Ana\n")
    assert call("get", "port") == (0, "8080\n")
    assert call("get", "theme") == (0, '{\n\t"dark": true\n}\n')
    assert call("get", "-t", "name") == (0, '"Ana"\n')
    assert call("get", "missing") == (0, "")
    assert call("set", "-s", "port=8081") == (0, "")
    assert call("get", "-d", "port") == (0, '{\n\t"port": "8081"\n}\n')
    assert call("set", "theme.dark!") == (0, "")
    assert call("unset", "name") == (0, "")
    assert call("get", "name", "port") == (0, '{\n\t"port": "8081"\n}\n')
    assert call("set", "Bad_Key=1")[0] == 1
    # It survives between runs.
    assert snap_ctl.answer(["get", "port"], info, snap_ctl.State(tmp_path / "state")) == (
        0,
        "8081\n",
    )


def test_snapctl_answers_what_has_no_snapd_here(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n    plugs: [home]\n")
    state = snap_ctl.State(tmp_path / "state")

    def call(*arguments):
        return snap_ctl.answer(list(arguments), info, state)

    assert call("is-connected", "home") == (0, "")
    assert call("is-connected", "camera") == (1, "")
    assert call("is-connected", "--list") == (0, "home\n")
    code, text = call("restart", "a.service")
    assert code == 1 and "cannot be managed from here" in text  # Never reported as done.
    assert call("system-mode") == (0, "system-mode: run\n")
    assert call("refresh", "--pending") == (0, "pending: none\n")
    assert call("set-health", "okay") == (0, "")
    code, text = call("install", "+models")
    assert code == 1 and "components" in text
    code, text = call("reboot", "--halt")
    assert code == 1 and "no equivalent" in text
    log = (tmp_path / "state/unsupported.log").read_text().splitlines()
    # Only requests with no equivalent are noted; services and components are
    # other matters.
    assert log == ['["reboot", "--halt"]']


def test_the_snapctl_client_talks_to_multipak(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    state = snap_ctl.State(tmp_path / "state")
    channel = tmp_path / "channel"
    client = tmp_path / "snapctl"
    client.write_text(snap_ctl.CLIENT.replace("/snap/.multipak/channel", str(channel)))
    with snap_ctl.Server(channel, info, state):
        assert subprocess.run(["sh", str(client), "set", "a=x y"]).returncode == 0
        result = subprocess.run(["sh", str(client), "get", "a"], capture_output=True, text=True)
        assert (result.returncode, result.stdout) == (0, "x y\n")
        result = subprocess.run(
            ["sh", str(client), "stop", "--now"], capture_output=True, text=True
        )
        assert result.returncode == 1 and "cannot be managed" in result.stderr
        result = subprocess.run(["sh", str(client), "model"], capture_output=True, text=True)
        assert result.returncode == 1 and "no equivalent" in result.stderr
        assert [p.name for p in channel.iterdir()] == ["requests"]
    assert not channel.exists()
    result = subprocess.run(["sh", str(client), "get", "a"], capture_output=True, text=True)
    assert result.returncode == 1 and "not available" in result.stderr


def test_a_reply_is_never_written_through_a_link(tmp_path):
    from multipak.snap import ctl as snap_ctl

    target = tmp_path / "victim"
    target.write_text("untouched")
    call = tmp_path / "call.abcdef"
    call.mkdir()
    (call / "args").write_bytes(b"get\0a\0")
    (call / "reply").symlink_to(target)
    descriptor = os.open(call, os.O_RDONLY | os.O_DIRECTORY)
    try:
        snap_ctl._reply(descriptor, 0, "written")
    finally:
        os.close(descriptor)
    assert target.read_text() == "untouched"


def test_zenity_command_lines_as_apps_write_them():
    from multipak.snap import dialog as snap_dialog

    # How tinyfiledialogs (Mindustry, among others) asks for a file.
    request = snap_dialog.parse(
        [
            "--file-selection",
            "--multiple",
            "--title=Import map",
            "--filename=/home/u/maps/",
            "--file-filter=Maps | *.msav *.mmap",
            "--file-filter=All files | *",
        ]
    )
    assert request.mode == "file-selection" and "multiple" in request.flags
    assert request.value("title") == "Import map"
    assert request.value("filename") == "/home/u/maps/"
    assert [snap_dialog.name_filter(f) for f in request.lists["file-filter"]] == [
        "Maps (*.msav *.mmap)",
        "All files (*)",
    ]
    assert snap_dialog.name_filter("*.png  *.jpg") == "*.png *.jpg (*.png *.jpg)"
    # The other way of giving a value, and options it ignores.
    request = snap_dialog.parse(["--question", "--text", "Sure?", "--attach=12", "--no-wrap"])
    assert (request.mode, request.value("text")) == ("question", "Sure?")
    assert snap_dialog.run(["--version"]) == (0, "4.0.1\n", True)
    code, text, output = snap_dialog.run(["--list", "--column=A"])
    assert (code, output) == (255, False) and "not available" in text
    for wrong in (["--info", "--error"], ["--title=x"], ["--entry", "--text"]):
        assert snap_dialog.run(wrong)[0] == 255


def test_the_zenity_client_passes_dialogs_to_multipak(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    state = snap_ctl.State(tmp_path / "state")
    channel = tmp_path / "channel"
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in snap_ctl.CLIENT_NAMES:
        (tools / name).write_text(snap_ctl.CLIENT.replace("/snap/.multipak/channel", str(channel)))
        (tools / name).chmod(0o755)
    calls = []

    def dialogs(arguments):
        calls.append(arguments)
        if "--extra-button=Later" in arguments:
            return 1, "Later\n", True
        if "--title=Cancel me" in arguments:
            return 1, "", True
        return 0, "/home/u/map one.msav\n", True

    zenity = str(tools / "zenity")
    with snap_ctl.Server(channel, info, state, dialogs=dialogs):
        result = subprocess.run(
            [zenity, "--file-selection", "--title=Open"], capture_output=True, text=True
        )
        assert (result.returncode, result.stdout) == (0, "/home/u/map one.msav\n")
        result = subprocess.run(
            [zenity, "--file-selection", "--title=Cancel me"], capture_output=True, text=True
        )
        assert (result.returncode, result.stdout, result.stderr) == (1, "", "")
        result = subprocess.run(
            [zenity, "--question", "--extra-button=Later"], capture_output=True, text=True
        )
        assert (result.returncode, result.stdout) == (1, "Later\n")
        # snapctl, the same client under its other name, still reaches snapctl.
        result = subprocess.run([str(tools / "snapctl"), "get", "a"], capture_output=True)
        assert result.returncode == 0
    assert calls[0] == ["--file-selection", "--title=Open"] and len(calls) == 3
    # Where nothing can be shown, such as a hook, zenity says so instead of hanging.
    with snap_ctl.Server(channel, info, state):
        result = subprocess.run([zenity, "--info"], capture_output=True, text=True)
        assert result.returncode == 1 and "cannot be shown" in result.stderr


def test_zenity_file_selection_is_shown_with_qt(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QFileDialog

    from multipak.snap import dialog as snap_dialog

    application = QApplication.instance() or QApplication([])
    (tmp_path / "map.msav").write_text("map")
    (tmp_path / "notes.txt").write_text("notes")

    def choose(name):
        dialog = next(w for w in application.topLevelWidgets() if isinstance(w, QFileDialog))
        assert dialog.windowTitle() == "Import map"
        assert dialog.nameFilters() == ["Maps (*.msav)", "All files (*)"]
        if name:
            dialog.selectFile(str(tmp_path / name))
            dialog.accept()
        else:
            dialog.reject()

    arguments = [
        "--file-selection",
        "--title=Import map",
        f"--filename={tmp_path}/",
        "--file-filter=Maps | *.msav",
        "--file-filter=All files | *",
    ]
    QTimer.singleShot(0, lambda: choose("map.msav"))
    result = snap_dialog.show(snap_dialog.parse(arguments))
    assert result == (0, f"{tmp_path}/map.msav\n", True)
    QTimer.singleShot(0, lambda: choose(""))
    assert snap_dialog.show(snap_dialog.parse(arguments)) == (1, "", True)


def test_package_text_is_never_read_as_markup():
    from multipak.kirigami.main import Welcome, _message_html
    from multipak.models import Package

    for field in ("architectures: ['<b>x</b>']", "type: <i>x</i>"):
        with pytest.raises(ValueError, match="invalid"):
            snap_meta.parse(f"name: a\n{field}\napps:\n  a:\n    command: a\n")
    # Whatever a message holds, the page shows it as it is.
    assert _message_html('<img src="http://e.invalid/x"> & a\nb') == (
        "<p>&lt;img src=&quot;http://e.invalid/x&quot;&gt; &amp; a<br>b</p>"
    )
    text = FIREFOX_PLUGS.replace("read: [/etc/firefox]", "read: ['/etc/<a href=x>*</a>']")
    package = Package(Path("a.snap"), "snap", "browser", "1", "amd64", snap=snap_meta.parse(text))
    welcome = Welcome(package=package)
    welcome.set_snap_details(snap_meta.refusal(package.snap, "x86_64"), [])
    assert "<a href" not in welcome.snapRefusal and "&lt;a href=x&gt;" in welcome.snapRefusal


def test_user_open_passes_on_only_what_snapd_allows(tmp_path):
    from multipak.snap import ctl as snap_ctl
    from multipak.snap import open as snap_open

    home = tmp_path / "home"
    (home / "docs").mkdir(parents=True)
    (home / "docs/a b.pdf").write_text("pdf")
    (home / "out").symlink_to("/etc")
    assert snap_open.target("https://example.org/x?y=1", home) == "https://example.org/x?y=1"
    assert snap_open.target("mailto:a@example.org", home) == "mailto:a@example.org"
    assert snap_open.target(f"{home}/docs/a b.pdf", home) == str(home / "docs/a b.pdf")
    assert snap_open.target(f"file://{home}/docs/a%20b.pdf", home) == str(home / "docs/a b.pdf")
    for refused in (
        "javascript:alert(1)",
        "smb://server/share",
        "file:///etc/passwd",
        "/etc/passwd",
        f"{home}/out/passwd",  # A link out of the home folder.
        f"{home}/missing.pdf",
        "docs/a b.pdf",
        "https://example.org/\nx",
    ):
        with pytest.raises(ValueError):
            snap_open.target(refused, home)
    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    state = snap_ctl.State(tmp_path / "state")
    opened = []
    opener = lambda text: (opened.append(text) or 0, "")  # noqa: E731
    assert snap_ctl.answer(["user-open", "https://e.org"], info, state, opener=opener) == (0, "")
    assert opened == ["https://e.org"]
    assert snap_ctl.answer(["user-open", "a", "b"], info, state, opener=opener)[0] == 1
    code, text = snap_ctl.answer(["user-open", "https://e.org"], info, state)
    assert code == 1 and "nothing can be opened" in text


def test_the_channel_answers_a_limited_number_of_requests_at_once(tmp_path, monkeypatch):
    from multipak.snap import ctl as snap_ctl

    monkeypatch.setattr(snap_ctl, "MAX_REQUESTS", 1)
    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    state = snap_ctl.State(tmp_path / "state")
    channel = tmp_path / "channel"
    zenity = tmp_path / "zenity"
    zenity.write_text(snap_ctl.CLIENT.replace("/snap/.multipak/channel", str(channel)))
    zenity.chmod(0o755)
    waiting, release = threading.Event(), threading.Event()

    def dialogs(_arguments):
        waiting.set()
        release.wait(10)
        return 0, "/home/u/x\n", True

    with snap_ctl.Server(channel, info, state, dialogs=dialogs):
        first = subprocess.Popen([str(zenity), "--file-selection"], stdout=subprocess.PIPE)
        assert waiting.wait(10)
        try:
            second = subprocess.run(
                [str(zenity), "--info"], capture_output=True, text=True, timeout=20
            )
            assert second.returncode == 1 and "too many requests" in second.stderr
            release.set()
            assert first.communicate(timeout=10)[0] == b"/home/u/x\n"
        finally:
            release.set()
            first.kill()
            first.wait(timeout=10)
        # The app's leftovers, even unreadable, do not outlive the run.
        (channel / "junk/deep").mkdir(parents=True)
        (channel / "junk").chmod(0)
    assert not channel.exists()


@needs_squashfs
def test_a_marker_that_is_a_link_is_not_taken_for_the_file(tmp_path):
    from multipak.process import Runner

    runner = Runner(threading.Event(), lambda _line: None)
    source = tmp_path / "source"
    (source / "meta").mkdir(parents=True)
    (source / "meta/snap.yaml").symlink_to("/etc/hostname")
    image = tmp_path / "linked.snap"
    subprocess.run(
        ["mksquashfs", str(source), str(image), "-noappend", "-quiet"],
        check=True,
        capture_output=True,
    )
    with pytest.raises(ValueError, match="does not contain"):
        snap.extract(runner, image, tmp_path / "out")


def test_the_log_never_holds_environment_values():
    from multipak.process import shown_command

    argv = ["bwrap", "--setenv", "GITHUB_TOKEN", "secret", "--ro-bind", "/a", "/b", "--setenv"]
    assert shown_command(argv) == [
        "bwrap",
        "--setenv",
        "GITHUB_TOKEN",
        "…",
        "--ro-bind",
        "/a",
        "/b",
        "--setenv",
    ]


def test_snapctl_set_cannot_grow_the_configuration_without_end(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    state = snap_ctl.State(tmp_path / "state")
    assert snap_ctl.answer(["set", "a=" + "x" * 1000], info, state)[0] == 0
    code, text = snap_ctl.answer(["set", "b=" + "y" * (snap_ctl.MAX_CONFIG + 1)], info, state)
    assert code == 1 and "too large" in text
    assert snap_ctl.answer(["get", "b"], info, state) == (0, "")  # Nothing was kept.


def test_a_pipe_in_place_of_the_request_does_not_hold_the_channel(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse("name: a\napps:\n  a:\n    command: a\n")
    state = snap_ctl.State(tmp_path / "state")
    channel = tmp_path / "channel"
    with snap_ctl.Server(channel, info, state) as server:
        call = channel / "call.abcdefgh"
        call.mkdir()
        os.mkfifo(call / "args")
        os.mkfifo(call / "reply")
        reader = os.open(call / "reply", os.O_RDONLY | os.O_NONBLOCK)
        try:
            thread = threading.Thread(target=server._handle, args=(call.name,))
            server._slots.acquire()
            thread.start()
            thread.join(5)
            assert not thread.is_alive()
            assert b"unreadable request" in os.read(reader, 4096)
        finally:
            os.close(reader)


def test_a_client_that_stops_reading_does_not_hold_the_reply(tmp_path, monkeypatch):
    from multipak.snap import ctl as snap_ctl

    monkeypatch.setattr(snap_ctl, "REPLY_SECONDS", 1)
    call = tmp_path / "call"
    call.mkdir()
    os.mkfifo(call / "reply")
    reader = os.open(call / "reply", os.O_RDONLY | os.O_NONBLOCK)
    directory_fd = os.open(call, os.O_RDONLY | os.O_DIRECTORY)
    try:
        started = time.monotonic()
        snap_ctl._reply(directory_fd, 0, "x" * (1024 * 1024))  # Far more than a pipe holds.
        assert time.monotonic() - started < 5
    finally:
        os.close(reader)
        os.close(directory_fd)
