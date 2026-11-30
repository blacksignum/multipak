# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import dataclasses
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from support.snap import FakeSystemd as FakeSystemd
from support.snap import _apply as _apply
from support.snap import _retry_control as _retry_control
from support.snap import _served as _served
from support.snap import _service_script_kills as _service_script_kills
from support.snap import fixtures as fixtures
from support.snap import local_store as local_store
from support.snap import needs_bubble as needs_bubble

from multipak.models import Transaction
from multipak.snap import backend as snap
from multipak.snap import meta as snap_meta


def test_services_are_read_with_their_order_and_what_they_lack():
    from multipak.snap import daemons as snap_daemons

    _tx, info = _served()
    assert snap_meta.refusal(info, "x86_64") == ""
    assert [app.name for app in snap_meta.applications(info)] == ["open"]
    assert snap_meta.runnable_services(info) == ("web", "db-sync", "db", "cron")
    assert snap_meta.idle_services(info) == ("tick (dbus)",)
    running, idle = snap_meta.limitations(info)
    assert "user account" in running and "1024" in running and "tick (dbus)" in idle
    assert snap_daemons.ordered(info) == ("db", "cron", "web", "db-sync")
    assert snap_daemons.ordered(info, ["db-sync", "db"]) == ("db-sync", "db")
    loop = snap_meta.parse(
        "name: l\napps:\n  a:\n    command: a\n    daemon: simple\n    after: [b]\n"
        "  b:\n    command: b\n    daemon: simple\n    after: [a]\n"
    )
    with pytest.raises(ValueError, match="loop"):
        snap_daemons.ordered(loop)
    with pytest.raises(ValueError, match="after"):
        snap_meta.parse("name: x\napps:\n  a:\n    command: a\n    after: [nothing]\n")
    with pytest.raises(ValueError, match="daemon"):
        snap_meta.parse("name: x\napps:\n  a:\n    command: a\n    daemon: always\n")


def test_services_start_as_the_users_systemd_units_in_order(monkeypatch):
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    tx, info = _served()
    systemd = FakeSystemd()
    services = snap_daemons.Services(tx, info, systemd)
    services.start_enabled()
    started = [argv for argv in systemd.calls if argv[0] == "systemd-run"]
    units = [next(i[7:] for i in argv if i.startswith("--unit=")) for argv in started]
    prefix = f"multipak-snap-{tx.id}-"
    # cron is install-mode: disable, tick's timer is not understood: neither starts.
    assert units == [prefix + name for name in ("db", "web", "db-sync")]
    web, sync = started[1], started[2]
    assert web[-5:] == ["multipak-snap", "--", "--service", tx.id, "web"]
    assert {"--user", "--collect", "--property=Restart=on-failure"} <= set(web)
    assert f"--property=Before={prefix}db-sync.service" in web
    assert f"--property=After={prefix}web.service" not in web
    assert {"--property=Type=oneshot", "--property=RemainAfterExit=yes"} <= set(sync)
    # Already running: not started twice.
    systemd.calls.clear()
    services.act("start", ["served.web"])
    assert not any(argv[0] == "systemd-run" for argv in systemd.calls)
    table = services.table([])
    assert "served.web      enabled   active    -" in table
    assert "served.cron     disabled  inactive  -" in table
    assert "served.tick     enabled   inactive  dbus" in table
    # Stopped with one request, so that systemd stops them at the same time, in the
    # reverse order where they have one.
    systemd.calls.clear()
    services.act("stop", ["served"])
    (stopped,) = [argv[3:] for argv in systemd.calls if argv[2] == "stop"]
    # cron never started (install-mode: disable): not asked.
    assert stopped == [prefix + n + ".service" for n in ("db-sync", "web", "db")]
    with pytest.raises(ValueError, match="unknown service"):
        services.act("start", ["other.web"])
    with pytest.raises(ValueError, match="cannot run these services yet"):
        services.act("start", ["served.tick"])


def test_service_requests_from_scripts_wait_and_failures_are_reported(monkeypatch):
    from multipak.snap import ctl as snap_ctl
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    tx, info = _served()
    systemd = FakeSystemd()
    deferred = snap_daemons.Services(tx, info, systemd, deferred=True)
    state = snap_ctl.State("/nonexistent")
    assert snap_ctl.answer(["restart", "served.web"], info, state, daemons=deferred) == (0, "")
    assert not any(argv[0] == "systemd-run" for argv in systemd.calls)
    unit = f"multipak-snap-{tx.id}-web.service"
    refusing = FakeSystemd(fail={unit})
    failing = snap_daemons.Services(tx, info, refusing)
    code, text = snap_ctl.answer(["start", "served.web"], info, state, daemons=failing)
    assert code == 1 and "Failed to start" in text
    refusing.active.add(unit)  # Running, but it will not stop.
    code, text = snap_ctl.answer(["stop", "served.web"], info, state, daemons=failing)
    assert code == 1 and "Access denied" in text


def test_a_service_that_ended_does_not_keep_the_others_from_stopping(monkeypatch):
    # systemctl refuses a whole stop request if one unit is not loaded, such as
    # Nextcloud's nextcloud-fixer once it has ended: only loaded units are asked.
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    tx, info = _served()
    prefix = f"multipak-snap-{tx.id}-"
    systemd = FakeSystemd()
    services = snap_daemons.Services(tx, info, systemd)
    services.start_enabled()
    systemd.active.discard(prefix + "db-sync.service")  # Ended and collected.
    systemd.calls.clear()
    services.stop_all()
    assert systemd.active == set()
    (stopped,) = [argv[3:] for argv in systemd.calls if argv[2] == "stop"]
    assert stopped == [prefix + n + ".service" for n in ("web", "db")]
    # One that will not stop: the rest still stop, one at a time, and it is told.
    services.start_enabled()
    systemd.fail.add(prefix + "db.service")
    with pytest.raises(RuntimeError, match="Could not stop") as raised:
        services.stop_all()
    assert str(raised.value).splitlines()[1:] == ["db: Access denied"]
    assert systemd.active == {prefix + "db.service"}
    # Nothing loaded: nothing to ask.
    systemd.active.clear()
    systemd.calls.clear()
    services.stop_all()
    assert not [argv for argv in systemd.calls if argv[2] == "stop"]


def test_the_service_script_signals_every_process_in_a_way_dash_understands():
    # dash, the shell of the bases, takes "kill -s TERM -1" for the option -1 and
    # signals nothing: the service then waited for its whole stop timeout.
    negative = [line for line in _service_script_kills() if re.search(r"\s-\d", line)]
    assert negative and all(" -- -" in line for line in negative)


@pytest.mark.skipif(
    not (shutil.which("dash") and shutil.which("bwrap")), reason="dash and bubblewrap are needed"
)
@pytest.mark.skipif(os.geteuid() == 0, reason="snaps run as a regular user")
def test_a_service_without_stop_mode_ends_at_once_under_dash(tmp_path):
    control = tmp_path / "control"
    os.mkfifo(control)
    script = tmp_path / "service.sh"
    script.write_text(snap.SERVICE.replace(snap.CONTROL, str(control)), encoding="utf-8")
    dash = shutil.which("dash")
    # A loop that waits in a foreground command, as the Nextcloud snap's services do.
    child = [dash, "-c", "while :; do sleep 300; done"]
    process = subprocess.Popen(
        ["bwrap", "--dev-bind", "/", "/", "--unshare-pid", "--die-with-parent", "--"]
        + [dash, str(script), *child],
        env={**os.environ, "MULTIPAK_STOP_ALL": "1"},
    )
    try:
        time.sleep(0.5)
        started = time.monotonic()
        assert snap.send_control(control, "stop TERM") or _retry_control(control)
        process.wait(timeout=10)
        assert time.monotonic() - started < 5
    finally:
        process.kill()
        process.wait()


@_apply(needs_bubble)
def test_a_service_runs_in_the_apps_bubble_and_uninstalling_stops_it(
    store, local_store, monkeypatch
):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap import ctl as snap_ctl
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    systemd = FakeSystemd()
    monkeypatch.setattr(snap, "runner_call", lambda runner: systemd)
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "served.snap", engine.runner))
    assert tx.status == "installed"
    # The configure script's restart waited; then what snapd starts was started.
    started = [argv for argv in systemd.calls if argv[0] == "systemd-run"]
    assert [argv[-1] for argv in started] == ["web"]
    assert any("user account" in warning for warning in tx.warnings)
    assert any("tick (dbus)" in warning for warning in tx.warnings)
    info, state = snap._context(store, tx)
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    services = snap_daemons.Services(tx, info, systemd)
    with snap_ctl.Server(channel, info, state, daemons=services):
        options, argv = snap.plan_launch(store, tx, "web", [], channel=channel, service=True)
        result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    data = store.snap_directory(tx.id) / "data" / tx.snap_revision
    # As root, as snapd runs services, but only in the bubble.
    assert (data / "ran").read_text() == f"0 web /root/snap/served/{tx.snap_revision}\n"
    assert "served.web" in result.stdout and "active" in result.stdout
    with pytest.raises(RuntimeError, match="cannot run this service yet"):
        snap.plan_launch(store, tx, "tick", [], service=True)
    with pytest.raises(RuntimeError, match="background services"):
        snap.plan_launch(store, tx, "web", [])
    # Stopping fails and the service still runs: nothing is removed, the snap stays
    # installed, and uninstalling can be tried again.
    web = f"multipak-snap-{tx.id}-web.service"
    systemd.fail.add(web)
    with pytest.raises(snap.ServicesStillRunning, match="still running: web"):
        engine.cleanup(tx)
    (kept,) = store.transactions()
    assert kept.status == "installed" and (data / "ran").exists()
    systemd.fail.discard(web)
    engine.cleanup(kept)
    assert store.transactions() == []
    # Stopping fails but nothing runs any more: the snap is removed.
    tx = engine.install_snap(inspect_package(local_store / "served.snap", engine.runner))
    systemd.active.clear()
    systemd.fail.add(f"multipak-snap-{tx.id}-web.service")
    engine.cleanup(tx)
    assert store.transactions() == []


@_apply(needs_bubble)
def test_apps_services_and_hooks_of_a_snap_share_its_tmp(store, local_store, monkeypatch):
    # Nextcloud's PHP finds the sockets MySQL and Redis leave in /tmp only if all
    # of the snap's services see the same /tmp, as with snapd.
    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    monkeypatch.setattr(snap, "runner_call", lambda runner: FakeSystemd())
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "served.snap", engine.runner))
    tmp = snap.private_tmp(tx)
    plans = {
        "service": snap.plan_launch(store, tx, "web", [], service=True)[0],
        "app": snap.plan_launch(store, tx, "open", [])[0],
        "hook": snap.plan_launch(store, tx, None, [], hook="configure")[0],
    }
    for kind, options in plans.items():
        index = options.index(str(tmp))
        assert options[index - 1 : index + 2] == ["--bind", str(tmp), "/tmp"], kind
    service = ["bwrap", *plans["service"], "--", "/bin/sh", "-c", "echo up > /tmp/server.sock"]
    assert subprocess.run(service, capture_output=True, text=True).returncode == 0
    app = ["bwrap", *plans["app"], "--", "/bin/sh", "-c", "cat /tmp/server.sock"]
    result = subprocess.run(app, capture_output=True, text=True)
    assert result.stdout == "up\n", result.stderr
    # Uninstalling removes it with the snap.
    engine.cleanup(tx)
    assert not tmp.parent.exists()


@_apply(needs_bubble)
def test_an_app_runs_as_administrator_only_in_its_bubble(store, local_store, monkeypatch):
    # Nextcloud's occ and manual-install refuse to run unless they are root, as with
    # sudo and snapd: asked for, the app runs as root of its own user namespace.
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap import ctl as snap_ctl

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    monkeypatch.setattr(snap, "runner_call", lambda runner: FakeSystemd())
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "served.snap", engine.runner))
    info, state = snap._context(store, tx)
    assert snap.admin_apps(info) == ["open"]
    assert snap.admin_label(info, "open") == "served.open"
    assert snap.admin_label(info, "served") == "served"
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    data = store.snap_directory(tx.id) / "data" / tx.snap_revision
    with snap_ctl.Server(channel, info, state):
        options, argv = snap.plan_launch(store, tx, "open", ["a b"], channel=channel, admin=True)
        # The app's own command, with its arguments; not a hook's.
        assert argv[-2:] == [f"/snap/served/{tx.snap_revision}/bin/web", "a b"]
        # (Its snapctl services call fails here: no services server in this test.)
        subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
        assert (data / "ran").read_text() == f"0  /root/snap/served/{tx.snap_revision}\n"
        probe = ["/bin/sh", "-c", 'echo "$(id -u) $USER"; cat /proc/self/uid_map']
        result = subprocess.run(["bwrap", *options, "--", *probe], capture_output=True, text=True)
        lines = result.stdout.split("\n")
        assert lines[0] == "0 root", result.stderr
        # Root in the bubble is the user on the computer: nothing more.
        assert lines[1].split() == ["0", str(os.getuid()), "1"]
        # Without asking, the same app runs as the user.
        options, argv = snap.plan_launch(store, tx, "open", [], channel=channel)
        subprocess.run(["bwrap", *options, "--", *argv], capture_output=True)
        assert (data / "ran").read_text().startswith(f"{os.getuid()} ")
    with pytest.raises(RuntimeError, match="background services"):
        snap.plan_launch(store, tx, "web", [], admin=True)
    with pytest.raises(ValueError):
        snap.plan_launch(store, tx, None, [], hook="configure", admin=True)
    engine.cleanup(tx)


def test_classic_snaps_are_never_run_as_administrator(monkeypatch):
    info = snap_meta.parse(
        "name: wide\nconfinement: classic\napps:\n  wide:\n    command: w\n"
        "  daemon:\n    command: d\n    daemon: simple\n"
    )
    assert snap.admin_apps(info) == []
    confined = dataclasses.replace(info, confinement="strict")
    assert snap.admin_apps(confined) == ["wide"]


def test_apps_with_a_window_are_never_run_as_administrator(tmp_path):
    # Firefox as root would leave files only root can change in the snap's data.
    from multipak.models import Transaction
    from multipak.store import Store

    info = snap_meta.parse(
        "name: cloud\napps:\n  cloud:\n    command: c\n  occ:\n    command: o\n"
        "  viewer:\n    command: v\n    desktop: usr/share/applications/viewer.desktop\n"
    )
    store = Store(tmp_path / "data", tmp_path / "applications")
    tx = Transaction(
        "a" * 32,
        "",
        "",
        "cloud",
        "1",
        "snap",
        "a" * 64,
        method="snap",
        status="installed",
        launchers=["multipak-" + "a" * 32 + "-snap-cloud.desktop"],
    )
    path = store.launcher(tx, tx.launchers[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"[Desktop Entry]\nType=Application\nName=Cloud\nExec=multipak-snap -- {tx.id} cloud %U\n"
    )
    graphical = snap.graphical_apps(store, tx)
    assert graphical == {"cloud"}
    # The menu shortcut and the desktop file of snap.yaml both mean a window.
    assert snap.admin_apps(info, graphical) == ["occ"]


@pytest.mark.parametrize(
    "text,values,delay",
    [
        ("10:00", ["*-*-* 10:00:00"], 0),
        ("mon-fri,10:00", ["Mon..Fri *-*-* 10:00:00"], 0),
        ("9:00~11:00", ["*-*-* 09:00:00"], 7199),
        ("23:00-01:00", ["*-*-* 23:00:00"], 7199),
        ("00:00-24:00/4", [f"*-*-* {h:02d}:00:00" for h in (0, 6, 12, 18)], 0),
        ("mon1,23:00,,sun", ["Mon *-*-01..07 23:00:00", "Sun *-*-* 00:00:00"], 86399),
    ],
)
def test_snap_timers_become_calendar_events(text, values, delay):
    from multipak.snap.timer import calendar

    assert calendar(text) == (values, delay)


@pytest.mark.parametrize("text", ["", "someday", "25:00", "mon5,10:00", "10:00/2", "mon,,"])
def test_timers_that_cannot_be_translated_are_refused(text):
    from multipak.snap.timer import calendar

    with pytest.raises(ValueError):
        calendar(text)


def test_timers_and_kinds_of_services_become_systemd_settings(monkeypatch):
    from multipak.models import Transaction
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    info = snap_meta.parse(
        "name: k\napps:\n"
        "  rotate:\n    command: r\n    daemon: oneshot\n    timer: 9:00~11:00\n"
        "  notifier:\n    command: n\n    daemon: notify\n"
        "  old:\n    command: o\n    daemon: forking\n"
    )
    tx = Transaction("b" * 32, "", "", "k", "1", "snap", "", method="snap")
    systemd = FakeSystemd()
    services = snap_daemons.Services(tx, info, systemd)
    services.start_enabled()
    rotate, notifier, old = (argv for argv in systemd.calls if argv[0] == "systemd-run")
    assert "--on-calendar=*-*-* 09:00:00" in rotate
    assert "--timer-property=RandomizedDelaySec=7199" in rotate
    # Run by the timer, again and again: no RemainAfterExit, no restarting.
    assert "--property=Type=oneshot" in rotate
    assert not any("RemainAfterExit" in item or "Restart=" in item for item in rotate)
    for argv in (notifier, old):
        assert not any(item.startswith("--property=Type=") for item in argv)
        assert "--property=Restart=on-failure" in argv
    timer = f"multipak-snap-{tx.id}-rotate.timer"
    assert systemd.active >= {timer} and services.state("rotate") == "active"
    # A timer's service is loaded with it.
    systemd.active.add(f"multipak-snap-{tx.id}-rotate.service")
    systemd.calls.clear()
    services.stop(["rotate"])
    # The timer first, so that it does not start the service again.
    assert [argv[3:] for argv in systemd.calls if argv[2] == "stop"] == [
        [timer, f"multipak-snap-{tx.id}-rotate.service"]
    ]


def test_socket_addresses_follow_what_snapd_allows():
    assert snap_meta.socket_address("$SNAP_DATA/a.sock", "system") == ("unix", "$SNAP_DATA/a.sock")
    assert snap_meta.socket_address("8080", "system") == ("tcp", "", 8080)
    assert snap_meta.socket_address("127.0.0.1:8080", "system") == ("tcp", "127.0.0.1", 8080)
    assert snap_meta.socket_address("[::1]:9000", "user") == ("tcp", "::1", 9000)
    for listen, scope in (
        ("80", "system"),
        ("$SNAP_USER_DATA/a", "system"),
        ("$SNAP_DATA/../x", "system"),
        ("@abstract", "system"),
        ("$XDG_RUNTIME_DIR/a", "system"),
    ):
        with pytest.raises(ValueError):
            snap_meta.socket_address(listen, scope)


@_apply(needs_bubble)
def test_forking_socket_and_user_services_run_as_snapd_runs_them(
    store, local_store, monkeypatch, tmp_path
):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap import ctl as snap_ctl

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    monkeypatch.setattr(snap, "_home", lambda: Path.home())
    systemd = FakeSystemd()
    monkeypatch.setattr(snap, "runner_call", lambda runner: systemd)
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "kinds.snap", engine.runner))
    info, state = snap._context(store, tx)
    data = store.snap_directory(tx.id) / "data"
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    # User services start with the session, through the desktop's autostart.
    autostart = snap._autostart_path(tx).read_text()
    assert f'"--services" "login" "{tx.id}"' in autostart
    # System services too: the user's systemd forgets them when the computer restarts.
    assert "Name=MultiPak snap kinds: forked, listener, mine" in autostart
    with snap_ctl.Server(channel, info, state):
        # forking: the bubble waits for what the service started.
        options, argv = snap.plan_launch(store, tx, "forked", [], channel=channel, service=True)
        assert "--unshare-pid" in options
        result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert (data / tx.snap_revision / "forked").read_text() == "done\n"
        # A socket: listening outside, handed to the service as 3 by its first name.
        app = info.app("listener")
        sockets = snap._listen(store, tx, info, app)
        try:
            path = data / "common/control.sock"
            assert path.is_socket() and path.stat().st_mode & 0o777 == 0o600
            options, argv = snap.plan_launch(
                store, tx, "listener", [], channel=channel, service=True, activation=["control"]
            )
            status, stopped = snap._supervise(["bwrap", *options, "--", *argv], sockets)
        finally:
            for item in sockets:
                item.close()
        assert (status, stopped) == (0, False)
        assert (data / "common/activated").read_text() == "1 control\n"
        # A user service runs as the user, with the user's snap folders.
        options, argv = snap.plan_launch(store, tx, "mine", [], channel=channel, service=True)
        subprocess.run(["bwrap", *options, "--", *argv], check=True)
    mine = Path.home() / "snap/kinds/common/mine"
    assert mine.read_text() == f"{os.getuid()} {Path.home()}/snap/kinds/{tx.snap_revision}\n"
    engine.cleanup(tx)
    assert not snap._autostart_path(tx).exists()


def test_what_follows_a_notify_service_waits_until_it_is_ready(store, monkeypatch):
    import socket

    from multipak.models import Transaction
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    info = snap_meta.parse(
        "name: n\napps:\n  db:\n    command: d\n    daemon: notify\n    before: [web]\n"
        "  web:\n    command: w\n    daemon: simple\n"
    )
    tx = Transaction("c" * 32, "", "", "n", "1", "snap", "", method="snap")
    channel = store.snap_directory(tx.id) / "channel"
    channel.mkdir(parents=True)
    listener = snap._NotifyListener(store, tx, "db", channel)
    systemd = FakeSystemd()
    checked = []

    def call(argv):
        result = systemd(argv)
        if argv[0] == "systemctl" and argv[3].endswith("-db.service"):
            checked.append(argv)
            if len(checked) == 3:
                # The service says it is ready, through the socket in the bubble.
                # (Inside, the path is short; here, through the folder's descriptor.)
                folder = os.open(channel, os.O_RDONLY)
                sender = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                sender.sendto(b"STATUS=loading\nREADY=1\n", f"/proc/self/fd/{folder}/notify")
                sender.close()
                os.close(folder)
                deadline = time.monotonic() + 5
                while not snap_daemons.ready_path(store, tx, "db").exists():
                    assert time.monotonic() < deadline
                    time.sleep(0.01)
        return result

    services = snap_daemons.Services(tx, info, call, store=store)
    monkeypatch.setattr(snap_daemons.time, "sleep", lambda _s: None)
    services.start(["db", "web"])
    started = [argv[-1] for argv in systemd.calls if argv[0] == "systemd-run"]
    assert started == ["db", "web"]
    # web was started only after db said it was ready.
    first_web = next(i for i, argv in enumerate(systemd.calls) if argv[-1] == "web")
    assert first_web > systemd.calls.index(checked[-1])
    assert services.state("db") == "active"
    listener.close()
    assert services.state("db") == "activating"


def test_a_notify_service_that_never_says_ready_does_not_block_forever(store, monkeypatch):
    from multipak.models import Transaction
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    info = snap_meta.parse(
        "name: n\napps:\n  db:\n    command: d\n    daemon: notify\n"
        "  web:\n    command: w\n    daemon: simple\n    after: [db]\n"
    )
    tx = Transaction("d" * 32, "", "", "n", "1", "snap", "", method="snap")
    now = [0.0]
    monkeypatch.setattr(snap_daemons.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    systemd = FakeSystemd()
    services = snap_daemons.Services(tx, info, systemd, store=store, clock=lambda: now[0])
    services.start_enabled()
    assert [argv[-1] for argv in systemd.calls if argv[0] == "systemd-run"] == ["db", "web"]
    assert now[0] >= snap_daemons.READY_SECONDS


@_apply(needs_bubble)
def test_the_snaps_system_users_are_in_its_bubble(store, local_store, monkeypatch):
    import pwd

    from multipak.engine import Engine
    from multipak.metadata import inspect_package

    # The ID mapping itself needs newuidmap: apps run as the user without it.
    monkeypatch.setattr(snap, "user_mapping", lambda info: [])
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "users.snap", engine.runner))
    options, argv = snap.plan_launch(store, tx, "list", [])
    result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    assert "snap_daemon:x:584788:584788::/nonexistent:/usr/bin/false" in result.stdout
    assert "snap_daemon:x:584788:" in result.stdout
    # And the computer's users are still there.
    assert pwd.getpwuid(os.getuid()).pw_name + ":" in result.stdout


def test_snapds_service_settings_reach_systemd_and_the_bubble(monkeypatch):
    from multipak.models import Transaction
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    info = snap_meta.parse(
        "name: s\napps:\n"
        "  db:\n    command: bin/db --x\n    daemon: simple\n    stop-timeout: 1m30s\n"
        "    restart-condition: on-abort\n    restart-delay: 2.5s\n    stop-mode: sighup\n"
        "    stop-command: bin/stop now\n    post-stop-command: bin/after\n"
        "    reload-command: bin/reload\n    command-chain: [bin/chain]\n"
        "  job:\n    command: bin/job\n    daemon: oneshot\n    start-timeout: 10s\n"
        "    restart-condition: never\n"
    )
    db = info.app("db")
    assert (db.stop_timeout, db.restart_delay, db.stop_mode) == (90, 2.5, "sighup")
    tx = Transaction("f" * 32, "", "", "s", "1", "snap", "", method="snap")
    systemd = FakeSystemd()
    snap_daemons.Services(tx, info, systemd).start_enabled()
    started = {argv[-1]: argv for argv in systemd.calls if argv[0] == "systemd-run"}
    assert "--property=TimeoutStopSec=105" in started["db"]
    assert "--property=Restart=on-failure" in started["db"]
    assert "--property=RestartSec=2.5" in started["db"]
    assert "--property=TimeoutStartSec=10" in started["job"]
    assert "--property=Restart=no" in started["job"]
    env = {"SNAP": "/snap/s/1"}
    extra = snap._service_environment(info, db, env)
    assert extra["MULTIPAK_STOP"] == "/snap/s/1/bin/chain /snap/s/1/bin/stop now"
    assert extra["MULTIPAK_POST_STOP"] == "/snap/s/1/bin/chain /snap/s/1/bin/after"
    assert extra["MULTIPAK_RELOAD"] == "/snap/s/1/bin/chain /snap/s/1/bin/reload"
    # sighup: only the main process; without stop-mode, all of them, as systemd does.
    assert extra["MULTIPAK_STOP_ALL"] == ""
    assert snap._service_environment(info, info.app("job"), env)["MULTIPAK_STOP_ALL"] == "1"
    for field, text in (
        ("stop-timeout", "soon"),
        ("restart-condition", "sometimes"),
        ("stop-mode", "sigkill"),
        ("stop-command", "../out"),
    ):
        with pytest.raises(ValueError, match=field):
            snap_meta.parse(f"name: s\napps:\n  a:\n    command: a\n    {field}: {text}\n")


def test_session_bus_names_start_user_services_only():
    session = (
        "slots:\n  name:\n    interface: dbus\n    bus: session\n    name: org.example.Svc\n"
        "  system:\n    interface: dbus\n    bus: system\n    name: org.example.Sys\n"
    )
    info = snap_meta.parse(
        "name: s\napps:\n"
        "  mine:\n    command: a\n    daemon: simple\n    daemon-scope: user\n"
        "    activates-on: [name]\n"
        "  bus:\n    command: b\n    daemon: dbus\n    daemon-scope: user\n"
        "    bus-name: org.example.Bus\n"
        "  other:\n    command: c\n    daemon: simple\n    daemon-scope: user\n"
        "    activates-on: [system]\n"
        "  root:\n    command: d\n    daemon: dbus\n    bus-name: org.example.Root\n" + session
    )
    assert info.app("mine").bus_names == ("org.example.Svc",)
    assert info.app("bus").bus_names == ("org.example.Bus",)
    # The system bus takes services only from the administrator.
    assert info.app("other").unsupported == ("activates-on",)
    assert info.app("root").unsupported == ("dbus",)


@_apply(needs_bubble)
def test_a_service_stops_with_its_commands_and_signal(store, local_store, monkeypatch):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap import ctl as snap_ctl

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    monkeypatch.setattr(snap, "runner_call", lambda runner: FakeSystemd())
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "stopping.snap", engine.runner))
    info, state = snap._context(store, tx)
    app = info.app("daemon")
    data = store.snap_directory(tx.id) / "data" / tx.snap_revision
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    with snap_ctl.Server(channel, info, state):
        os.mkfifo(channel / "control", 0o600)
        options, argv = snap.plan_launch(store, tx, "daemon", [], channel=channel, service=True)
        run = snap._ServiceRun(["bwrap", *options, "--", *argv], [], channel, app, None)
        deadline = time.monotonic() + 10
        while not (data / "started").exists():
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert snap.send_control(channel / "control", "reload")
        while not (data / "reloaded").exists():
            assert time.monotonic() < deadline
            time.sleep(0.05)
        run.request_stop()
        status, _stopped = run.run()
    # stop-command first, then the signal (HUP, from stop-mode), then post-stop.
    assert (data / "log").read_text().splitlines() == ["stop-command", "got HUP", "post-stop"]
    assert status == 0


@pytest.mark.parametrize(
    "settings,ready",
    [
        # Never says it is ready within its start timeout.
        ("    daemon: notify\n    start-timeout: 300ms\n", False),
        # Ready, but misses its watchdog.
        ("    daemon: simple\n    watchdog-timeout: 300ms\n", True),
    ],
)
def test_a_service_that_fails_its_timeouts_is_stopped_as_failed(tmp_path, settings, ready):

    info = snap_meta.parse(f"name: s\napps:\n  d:\n    command: d\n{settings}")
    notify = SimpleNamespace(is_ready=ready, last_ping=None)
    # No control channel here: it is ended for good at once.
    run = snap._ServiceRun(["sleep", "30"], [], tmp_path, info.app("d"), notify)
    started = time.monotonic()
    status, stopped = run.run()
    # A failure, so that systemd restarts it as its restart-condition says.
    assert (status, stopped) == (1, False)
    assert time.monotonic() - started < 10


def test_session_bus_names_are_written_and_removed_with_the_snap(tmp_path, monkeypatch):

    from multipak.models import Transaction

    monkeypatch.setattr(snap, "_home", lambda: tmp_path)
    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    info = snap_meta.parse(
        "name: s\napps:\n  mine:\n    command: a\n    daemon: dbus\n"
        "    daemon-scope: user\n    bus-name: org.example.Mine\n"
        "  taken:\n    command: b\n    daemon: dbus\n    daemon-scope: user\n"
        "    bus-name: org.example.Taken\n"
    )
    tx = Transaction("a" * 32, "", "", "s", "1", "snap", "", method="snap")
    calls, logs = [], []
    engine = SimpleNamespace(runner=SimpleNamespace(run=lambda argv, **_k: calls.append(argv)))
    engine._log = logs.append
    services = tmp_path / ".local/share/dbus-1/services"
    services.mkdir(parents=True)
    (services / "org.example.Taken.service").write_text("[D-BUS Service]\nName=other\n")
    snap._write_bus_services(engine, tx, info)
    text = (services / "org.example.Mine.service").read_text()
    assert "Name=org.example.Mine" in text
    assert f'"--services" "start" "{tx.id}" "mine"' in text
    # Another program's name is left alone.
    assert "Name=other" in (services / "org.example.Taken.service").read_text()
    assert any("org.example.Taken" in line for line in logs)
    assert calls and calls[-1][-1] == "ReloadConfig"
    snap._remove_bus_services(engine, tx)
    assert sorted(p.name for p in services.iterdir()) == ["org.example.Taken.service"]


def test_a_snap_cannot_take_a_bus_name_of_the_system_or_of_a_running_program(tmp_path, monkeypatch):

    from multipak.models import Transaction

    monkeypatch.setattr(snap, "_home", lambda: tmp_path)
    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    apps = "".join(
        f"  a{index}:\n    command: a\n    daemon: dbus\n    daemon-scope: user\n"
        f"    bus-name: {name}\n"
        for index, name in enumerate(
            (
                "org.example.Free",
                "org.example.Activatable",
                "org.example.Running",
                "org.freedesktop.secrets",
            )
        )
    )
    info = snap_meta.parse("name: s\napps:\n" + apps)
    tx = Transaction("b" * 32, "", "", "s", "1", "snap", "", method="snap")
    calls, logs = [], []

    def run(argv, **_kwargs):
        calls.append(argv)
        if argv[-1] == "ListNames":
            return 'as 3 "org.freedesktop.DBus" ":1.7" "org.example.Running"\n'
        if argv[-1] == "ListActivatableNames":
            free = tmp_path / ".local/share/dbus-1/services/org.example.Free.service"
            extra = ' "org.example.Free"' if free.exists() else ""
            return 'as 2 "org.freedesktop.DBus" "org.example.Activatable"' + extra + "\n"
        return ""

    engine = SimpleNamespace(runner=SimpleNamespace(run=run))
    engine._log = logs.append
    snap._write_bus_services(engine, tx, info)
    services = tmp_path / ".local/share/dbus-1/services"
    assert sorted(p.name for p in services.iterdir()) == ["org.example.Free.service"]
    for name in ("org.example.Activatable", "org.example.Running", "org.freedesktop.secrets"):
        assert any(name in line for line in logs)
    # Its own file, written before (an update), is kept although the bus now knows it.
    logs.clear()
    snap._write_bus_services(engine, tx, info)
    assert (services / "org.example.Free.service").exists() and not any(
        "org.example.Free" in line for line in logs
    )


def test_stopping_goes_through_the_launcher_and_restarts_are_limited(store, monkeypatch):
    from multipak.models import Transaction
    from multipak.snap import daemons as snap_daemons

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    info = snap_meta.parse("name: s\napps:\n  web:\n    command: w\n    daemon: simple\n")
    tx = Transaction("a" * 32, "", "", "s", "1", "snap", "", method="snap")
    systemd = FakeSystemd()
    snap_daemons.Services(tx, info, systemd).start(["web"])
    (argv,) = [item for item in systemd.calls if item[0] == "systemd-run"]
    assert f'--property=ExecStop="multipak-snap" "--" "--services" "halt" "{tx.id}" "web"' in argv
    assert {"--property=StartLimitBurst=5", "--property=RestartSec=2"} <= set(argv)
    # halt: the launcher is asked to end, and waited for.
    running = snap.running_path(store, tx, "web")
    running.parent.mkdir(parents=True)
    running.write_text("channel")
    halt = snap.halt_path(store, tx, "web")
    threading.Timer(0.3, running.unlink).start()
    snap._halt(store, tx, info.app("web"))
    assert halt.exists() and not running.exists()
    assert snap._ending(halt, None)


@pytest.mark.skipif(not shutil.which("bwrap"), reason="bubblewrap is needed")
@pytest.mark.parametrize("shell", ["sh", "dash", "bash"])
def test_a_system_service_does_not_get_the_same_process_numbers_each_start(shell, tmp_path):
    # A stale pid file of a daemon killed outright must not name the number the next
    # start gets in its new process namespace, or the daemon thinks it is already running.
    if not shutil.which(shell):
        pytest.skip(f"{shell} is needed")
    control = tmp_path / "control"
    control.touch()
    script = snap.SERVICE.replace("/snap/.multipak/channel/control", str(control))
    bubble = ["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--unshare-pid"]
    bubble += ["--dev-bind", "/", "/", "--proc", "/proc", "--"]
    numbers = set()
    for _ in range(4):
        result = subprocess.run(
            [*bubble, shell, "-c", script, "multipak-service", "sh", "-c", "echo $$"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        numbers.add(int(result.stdout))
    # Without the capability to set it (bubblewrap's own namespace drops them all),
    # a random number of them was used up first.
    assert len(numbers) > 1 and max(numbers) > 3
    with_capability = [*bubble[:-1], "--cap-add", "CAP_SYS_ADMIN", "--"]
    result = subprocess.run(
        [*with_capability, shell, "-c", script, "multipak-service", "sh", "-c", "echo $$"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert int(result.stdout) > 1000, result.stderr


def test_the_session_starts_system_services_the_computer_restart_forgot(
    store, monkeypatch, tmp_path
):
    from multipak import store as store_module

    monkeypatch.setattr(snap, "launcher_invocation", lambda: ["multipak-snap", "--"])
    monkeypatch.setattr(snap, "_home", lambda: tmp_path)
    info = snap_meta.parse(
        "name: cloud\napps:\n  db:\n    command: d\n    daemon: simple\n"
        "  off:\n    command: o\n    daemon: simple\n    install-mode: disable\n"
        "  mine:\n    command: m\n    daemon: simple\n    daemon-scope: user\n"
    )
    tx = Transaction("d" * 32, "", "", "cloud", "1", "snap", "", method="snap", status="installed")
    store.save(tx)
    monkeypatch.setattr(store_module, "Store", lambda: store)
    monkeypatch.setattr(snap, "_context", lambda store, tx: (info, None))
    started = []

    class FakeServices:
        def __init__(self, tx, info, *args, **kwargs):
            pass

        def start_enabled(self, scope=None):
            started.append(scope)

        def act(self, action, names):
            return ""

    monkeypatch.setattr(snap, "Services", FakeServices)
    path = snap._autostart_path(tx)
    # Installed by an older MultiPak, without the entry: starting its services writes it.
    assert not path.exists()
    snap.control_services(tx.id, "start", [])
    text = path.read_text()
    assert "Name=MultiPak snap cloud: db, mine" in text
    assert f'"--services" "login" "{tx.id}"' in text
    snap.control_services(tx.id, "login", [])
    assert started == [None]  # Every enabled service, of both scopes.
