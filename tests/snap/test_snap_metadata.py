# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import os
from pathlib import Path

import pytest
from support.snap import FIREFOX as FIREFOX
from support.snap import _with_users as _with_users
from support.snap import subordinate as subordinate

from multipak.models import Transaction
from multipak.snap import backend as snap
from multipak.snap import meta as snap_meta


def test_metadata_reads_apps_content_and_layouts():
    info = snap_meta.parse(FIREFOX)
    assert (info.name, info.base, info.confinement, info.kind) == (
        "firefox",
        "core22",
        "strict",
        "app",
    )
    assert info.app("firefox").command_chain == ("snap/command-chain/desktop-launch",)
    assert [(p.name, p.provider) for p in info.content] == [
        ("gnome-42-2204", "gnome-42-2204"),
        ("gtk-3-themes", "gtk-common-themes"),
    ]
    assert snap.runtime_names(info) == ["core22", "gnome-42-2204", "gtk-common-themes"]
    assert snap_meta.refusal(info, "x86_64") == ""


def test_defaults_follow_snapd():
    info = snap_meta.parse("name: tool\napps:\n  tool:\n    command: bin/tool\n")
    assert (info.base, info.confinement, info.version) == ("core", "strict", "Not provided")


@pytest.mark.parametrize(
    "extra,reason",
    [
        ("    daemon: simple\n    activates-on: [x]\n", "services that MultiPak cannot run"),
        ("    daemon: dbus\n", "cannot run yet: server (dbus)"),
        ("    daemon: simple\n    timer: 'someday'\n", "cannot run yet: server (timer)"),
        ("    daemon: simple\n    sockets:\n      s:\n        listen-stream: 80\n", "(sockets)"),
        ("    plugs: [docker-support]\n", "system-level permissions"),
    ],
)
def test_services_and_system_permissions_are_refused(extra, reason):
    info = snap_meta.parse(f"name: server\napps:\n  server:\n    command: bin/s\n{extra}")
    assert reason in snap_meta.refusal(info, "x86_64")


def test_system_components_and_other_architectures_are_refused():
    base = snap_meta.parse("name: core24\ntype: base\n")
    assert "system component" in snap_meta.refusal(base, "x86_64")
    arm = snap_meta.parse("name: a\narchitectures: [arm64]\napps:\n  a:\n    command: a\n")
    assert "cannot run on this computer" in snap_meta.refusal(arm, "x86_64")
    assert snap_meta.refusal(arm, "aarch64") == ""


def test_components_are_reported_not_refused():
    info = snap_meta.parse(
        "name: a\napps:\n  a:\n    command: a\ncomponents:\n  models:\n    type: standard\n"
    )
    assert info.components == ("models",)
    assert snap_meta.refusal(info, "x86_64") == ""
    (warning,) = snap_meta.limitations(info)
    assert "optional components are not installed: models" in warning
    assert "may not work" in warning
    assert snap_meta.limitations(info, installed=("models",)) == []
    assert info.component_details == (snap_meta.Component("models", "standard", ""),)


def test_only_snapds_shared_system_accounts_are_provided():
    assert snap_meta.refusal(_with_users(["snap_daemon", "_daemon_"]), "x86_64") == ""
    refusal = snap_meta.refusal(_with_users(["snap_daemon", "snap_microk8s"]), "x86_64")
    assert "system user accounts (snap_microk8s)" in refusal
    # A name not fit to show is still a name the snap needs: refused, never ignored.
    assert "system user accounts" in snap_meta.refusal(_with_users(["'odd name'"]), "x86_64")


def test_system_users_get_the_last_subordinate_ids(subordinate):
    mapping = snap.user_mapping(_with_users(["_daemon_", "snap_daemon"]))
    uid, gid = os.getuid(), os.getgid()
    assert mapping == [
        "unshare",
        f"--map-users=0:{uid}:1",
        f"--map-groups=0:{gid}:1",
        "--map-users=584788:589823:1",
        "--map-groups=584788:665535:1",
        "--map-users=584792:589822:1",
        "--map-groups=584792:665534:1",
        "--setuid",
        "0",
        "--setgid",
        "0",
        "--",
    ]
    assert snap.user_mapping(_with_users([])) == []
    options = ["--unshare-user", "--uid", "0", "--gid", "0", "--die-with-parent"]
    command = snap.bubble_command(_with_users(["snap_daemon"]), options, ["run"])
    # bubblewrap joins the namespace unshare made, instead of making one with root only.
    assert command[0] == "unshare" and command[-4:] == ["bwrap", "--die-with-parent", "--", "run"]
    # Apps run as the user, as always.
    app = snap.bubble_command(_with_users(["snap_daemon"]), ["--die-with-parent"], ["run"])
    assert app == ["bwrap", "--die-with-parent", "--", "run"]
    # As plan_launch gives them to a service: the identity after other options.
    service = snap.bubble_command(
        _with_users(["snap_daemon"]), ["--unshare-pid", "--clearenv", *options], ["run"]
    )
    assert service[0] == "unshare"
    assert service[service.index("bwrap") :] == [
        "bwrap",
        "--unshare-pid",
        "--clearenv",
        "--die-with-parent",
        "--",
        "run",
    ]


def test_without_subordinate_ids_system_users_are_explained(subordinate, monkeypatch):
    subordinate["/etc/subgid"] = ""
    with pytest.raises(RuntimeError, match="subordinate IDs"):
        snap.user_mapping(_with_users(["snap_daemon"]))


def test_the_bubble_knows_the_system_users(subordinate, store):

    tx = Transaction("e" * 32, "", "", "a", "1", "snap", "", method="snap")
    (passwd, local_passwd), (group, local_group) = snap._accounts(
        store, tx, _with_users(["snap_daemon"])
    )
    assert (passwd, group) == ("/etc/passwd", "/etc/group")
    # The computer's own snap_daemon line, if any, gives way to snapd's.
    assert Path(local_passwd).read_text().splitlines() == [
        "root:x:0:0::/root:/bin/sh",
        "snap_daemon:x:584788:584788::/nonexistent:/usr/bin/false",
    ]
    assert Path(local_group).read_text() == "root:x:0:\nsnap_daemon:x:584788:\n"


def test_content_without_a_provider_is_reported():
    info = snap_meta.parse(
        "name: a\napps:\n  a:\n    command: a\nplugs:\n"
        "  themes:\n    interface: content\n    content: gtk-3-themes\n"
        "    target: $SNAP/data-dir/themes\n"
        "  odd:\n    interface: content\n    content: <b>x</b>\n    target: $SNAP/odd\n"
        "  unused:\n    interface: content\n    content: nothing\n"
    )
    # Not mounted, not downloaded, but shown; markup from the package is never shown.
    assert info.content == () and info.unprovided == ("gtk-3-themes", "odd")
    assert snap_meta.refusal(info, "x86_64") == ""
    (warning,) = snap_meta.limitations(info)
    assert "gtk-3-themes, odd" in warning


@pytest.mark.parametrize(
    "path,source",
    [
        ("/tmp/x", "$SNAP/x"),
        ("/var/lib/snapd/x", "$SNAP/x"),
        ("/usr/share/x", "/etc/shadow"),
        ("/usr/share/../x", "$SNAP/x"),
    ],
)
def test_layouts_snapd_would_refuse_are_refused(path, source):
    info = snap_meta.parse(
        f"name: a\napps:\n  a:\n    command: a\nlayout:\n  {path}:\n    bind: {source}\n"
    )
    variables = {"SNAP": "/snap/a/1", "SNAP_DATA": "/var/snap/a/1", "SNAP_COMMON": "/var/snap/a/c"}
    with pytest.raises(ValueError):
        snap_meta.check_layouts(info, variables)


def test_commands_cannot_leave_the_snap():
    with pytest.raises(ValueError):
        snap_meta.parse("name: a\napps:\n  a:\n    command: ../../usr/bin/sh\n")
