# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import dataclasses
import os
import shutil
import stat
import subprocess
import threading
from pathlib import Path

import pytest
from support.snap import EXISTS as EXISTS
from support.snap import FIREFOX_PLUGS as FIREFOX_PLUGS
from support.snap import HOST as HOST
from support.snap import _apply as _apply
from support.snap import fixtures as fixtures
from support.snap import installed as installed
from support.snap import local_store as local_store
from support.snap import minimal_base as minimal_base
from support.snap import needs_bubble as needs_bubble
from support.snap import pairs as pairs
from support.snap import request_for as request_for

from multipak.models import Transaction
from multipak.snap import backend as snap
from multipak.snap import meta as snap_meta
from multipak.snap.sandbox import Entry, Mount, Request, build


def test_strict_snaps_see_their_base_with_host_directories_on_top(tmp_path):
    arguments, _ = build(request_for(tmp_path), HOST.get, EXISTS.__contains__)
    order = pairs(arguments)
    assert order[1] == ("--tmpfs", "/")
    assert ("--ro-bind", "/usr") in order and ("--symlink", "/bin") in order
    assert ("--ro-bind", "/etc") in order  # The base's, with the computer's entries.
    assert ("--bind", "/var/home") in order  # Atomic systems keep homes there.
    assert ("--ro-bind", "/var/lib/snapd/hostfs") in order
    assert ("--ro-bind", "/snap/hello/x1") in order
    assert ("--symlink", "/snap/core22/current") in order
    assert ("--dir", "/run/user/1000/snap.hello") in order
    # Parents are always mounted before their children.
    destinations = [d for o, d in order if d and o not in ("--setenv", "--chdir")]
    for index, path in enumerate(destinations):
        for parent in destinations[index + 1 :]:
            assert not (path.startswith(parent + "/") and parent != "/"), (path, parent)


def test_the_snaps_own_tmp_replaces_a_tmp_of_one_run(tmp_path):
    exists = EXISTS | {"/tmp/.X11-unix"}
    plain = request_for(tmp_path)
    order = pairs(build(plain, HOST.get, exists.__contains__)[0])
    assert ("--tmpfs", "/tmp") in order
    request = dataclasses.replace(plain, tmp=str(tmp_path / "own-tmp"))
    arguments = build(request, HOST.get, exists.__contains__)[0]
    order = pairs(arguments)
    assert ("--tmpfs", "/tmp") not in order
    index = arguments.index(str(tmp_path / "own-tmp"))
    assert arguments[index - 1 : index + 2] == ["--bind", str(tmp_path / "own-tmp"), "/tmp"]
    # The X server's sockets still come from the computer, on top of it.
    assert order.index(("--bind", "/tmp")) < order.index(("--ro-bind", "/tmp/.X11-unix"))


def test_the_snaps_own_tmp_is_made_private_and_kept(private_tmp_root):
    tx = Transaction("c" * 32, "", "", "served", "1", "snap", "", method="snap")
    tmp = snap.private_tmp(tx)
    assert tmp == private_tmp_root / tx.id / "tmp"
    assert stat.S_IMODE(private_tmp_root.stat().st_mode) == 0o700
    assert stat.S_IMODE((private_tmp_root / tx.id).stat().st_mode) == 0o700
    # As /tmp: sticky and open to all, also for the snap's system users.
    assert stat.S_IMODE(tmp.stat().st_mode) == 0o1777
    (tmp / "mysql.sock").write_text("")
    assert snap.private_tmp(tx) == tmp and (tmp / "mysql.sock").exists()
    other = Transaction("d" * 32, "", "", "other", "1", "snap", "", method="snap")
    assert snap.private_tmp(other) != tmp
    with pytest.raises(ValueError):
        snap.private_tmp(Transaction("../x", "", "", "x", "1", "snap", "", method="snap"))


def test_a_planted_link_is_never_used_as_the_snaps_tmp(tmp_path, monkeypatch):
    # In the computer's /tmp, anyone could have made the folder first.
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    root = tmp_path / "root"
    root.symlink_to(elsewhere)
    monkeypatch.setattr(snap, "PRIVATE_TMP_ROOT", str(root))
    tx = Transaction("c" * 32, "", "", "served", "1", "snap", "", method="snap")
    with pytest.raises(RuntimeError, match="/tmp folder"):
        snap.private_tmp(tx)
    assert list(elsewhere.iterdir()) == []


def test_mounts_below_a_linked_base_directory_follow_the_link(tmp_path):
    # core24 makes /lib a link to usr/lib; the computer's kernel modules then belong at
    # /usr/lib/modules, where snapd's mount also ends up.
    request = request_for(tmp_path)
    (tmp_path / "base/lib").symlink_to("usr/lib")
    (tmp_path / "base/usr/lib/modules").mkdir()
    exists = EXISTS | {"/lib/modules", "/usr/lib/modules", "/lib/firmware"}
    order = pairs(build(request, HOST.get, exists.__contains__)[0])
    assert ("--symlink", "/lib") in order
    assert ("--ro-bind", "/usr/lib/modules") in order
    # Missing in the base: /usr/lib is recreated with its entries to hold the mount point.
    assert ("--ro-bind", "/usr/lib/firmware") in order
    assert ("--tmpfs", "/usr/lib") in order
    assert not [d for _o, d in order if d and d.startswith("/lib/")]


@pytest.mark.parametrize("target", ["/usr/lib", "./usr/lib", "../../../usr/lib", "usr/x/../lib"])
def test_links_are_followed_inside_the_bubble_whatever_their_form(tmp_path, target):
    # Absolute and relative targets alike are paths inside the bubble, never on the
    # computer, and ".." cannot climb above the bubble's root.
    request = request_for(tmp_path)
    (tmp_path / "base/lib").symlink_to(target)
    (tmp_path / "base/usr/lib/modules").mkdir()
    exists = EXISTS | {"/lib/modules"}
    order = pairs(build(request, HOST.get, exists.__contains__)[0])
    assert ("--ro-bind", "/usr/lib/modules") in order
    assert not [d for _o, d in order if d and (d.startswith("/lib/") or ".." in d)]


@pytest.mark.parametrize("links", [{"lib": "lib"}, {"lib": "lib2", "lib2": "/lib"}])
def test_circular_links_stop_the_launch(tmp_path, links):
    request = request_for(tmp_path)
    for name, target in links.items():
        (tmp_path / "base" / name).symlink_to(target)
    exists = EXISTS | {"/lib/modules"}
    with pytest.raises(ValueError, match="too many symbolic links"):
        build(request, HOST.get, exists.__contains__)


def test_a_layout_inside_a_content_target_binds_the_providers_file(tmp_path):
    # Okular binds $SNAP/gpu-2404/libdrm, which mesa-2404 provides, at /usr/share/libdrm.
    provider = tmp_path / "mesa"
    (provider / "libdrm").mkdir(parents=True)
    (provider / "escape").symlink_to("/etc")
    content = (("/snap/hello/x1/gpu-2404", str(provider)),)
    layouts = (
        snap_meta.Layout("/usr/share/libdrm", "bind", "/snap/hello/x1/gpu-2404/libdrm"),
        snap_meta.Layout("/usr/share/gone", "bind", "/snap/hello/current/gpu-2404/gone"),
    )
    arguments, _ = build(
        request_for(tmp_path, layouts=layouts, content=content), HOST.get, EXISTS.__contains__
    )
    index = arguments.index("/usr/share/libdrm")
    assert arguments[index - 2 : index] == ["--ro-bind", str(provider / "libdrm")]
    # A source the provider does not have is left out, instead of failing to start.
    assert "/usr/share/gone" not in arguments
    # A link out of the provider is never followed.
    escape = (snap_meta.Layout("/usr/share/x", "bind", "/snap/hello/x1/gpu-2404/escape"),)
    with pytest.raises(ValueError, match="leaves"):
        build(
            request_for(tmp_path / "again", layouts=escape, content=content),
            HOST.get,
            EXISTS.__contains__,
        )


def test_a_layout_on_a_missing_path_recreates_its_parent_with_the_original_entries(tmp_path):
    layout = snap_meta.Layout("/usr/share/libdrm", "bind", "/snap/hello/x1/libdrm")
    (tmp_path / "app/libdrm").mkdir(parents=True)
    arguments, _ = build(request_for(tmp_path, layouts=(layout,)), HOST.get, EXISTS.__contains__)
    order = pairs(arguments)
    mimic = order.index(("--tmpfs", "/usr/share"))
    assert order.index(("--ro-bind", "/usr")) < mimic
    assert ("--ro-bind", "/usr/share/doc") in order[mimic:]
    assert ("--ro-bind", "/usr/share/icons") in order[mimic:]
    assert order.index(("--ro-bind", "/usr/share/libdrm")) > mimic
    source = arguments[arguments.index("/usr/share/libdrm") - 1]
    assert source == str(tmp_path / "app/libdrm")


def test_classic_snaps_see_the_host_with_snap_added(tmp_path):
    arguments, _ = build(request_for(tmp_path, classic=True), HOST.get, EXISTS.__contains__)
    order = pairs(arguments)
    assert ("--bind", "/usr") in order and ("--symlink", "/home") in order
    assert ("--ro-bind", "/snap/core22/7") in order
    assert not any(dest == "/var/lib/snapd/hostfs" for _option, dest in order)


def test_etc_is_the_bases_with_the_computers_own_entries(tmp_path):
    request = request_for(tmp_path)
    base = Path(request.base.path)
    (base / "etc/ssl/certs").mkdir(parents=True)
    (base / "etc/passwd").write_text("root:x:0:0::/root:/bin/sh\n")
    (base / "etc/localtime").symlink_to("/usr/share/zoneinfo/Etc/UTC")
    listings = dict(HOST)
    listings["/etc"] = [
        Entry("passwd", "f"),
        Entry("fonts", "d"),
        Entry("localtime", "l", "../usr/share/zoneinfo/America/Sao_Paulo"),
        Entry("resolv.conf", "l", "../run/systemd/resolve/stub-resolv.conf"),
        Entry("ssl", "d"),
        Entry("pki", "d"),
    ]
    exists = EXISTS | {f"/etc/{e.name}" for e in listings["/etc"]}
    arguments, _ = build(request, listings.get, exists.__contains__)
    order = pairs(arguments)

    def source(destination):
        return arguments[len(arguments) - 1 - arguments[::-1].index(destination) - 1]

    # The base's /etc, recreated so that the computer's entries can be added.
    assert ("--tmpfs", "/etc") in order
    assert source("/etc/ssl") == str(base / "etc/ssl")
    for name in ("passwd", "fonts", "localtime"):
        assert source(f"/etc/{name}") == f"/etc/{name}"
    # A link into /run stays a link, so it follows the live file.
    assert ("--symlink", "/etc/resolv.conf") in order
    assert "/etc/pki" not in arguments
    # On Debian and Ubuntu, the computer's certificates are used, as snapd does.
    debian = exists | {"/etc/debian_version"}
    arguments, _ = build(request, listings.get, debian.__contains__)
    assert source("/etc/ssl") == "/etc/ssl"


def test_declared_interfaces_bring_the_host_directories_snapd_mounts(tmp_path):
    from dataclasses import replace

    listings = dict(HOST)
    listings["/usr/share"] = [Entry("fonts", "d"), Entry("doc", "d"), Entry("nvidia", "d")]
    listings["/var/cache"] = [Entry("fontconfig", "d")]
    exists = EXISTS | {"/usr/share/fonts", "/usr/share/doc", "/usr/share/nvidia"}
    exists |= {"/var/cache/fontconfig"}
    plain = request_for(tmp_path)
    arguments, _ = build(plain, listings.get, exists.__contains__)
    assert "/usr/share/fonts" not in arguments
    request = replace(
        plain, interfaces=frozenset({"desktop", "opengl"}), font_cache=False, private_shm=True
    )
    arguments, _ = build(request, listings.get, exists.__contains__)
    order = pairs(arguments)
    assert ("--ro-bind", "/usr/share/fonts") in order
    assert ("--ro-bind", "/usr/share/nvidia") in order
    assert "/var/cache/fontconfig" not in arguments  # Not on Fedora and Arch.
    assert "/usr/share/doc" not in arguments[arguments.index("/usr/share/fonts") :]
    assert order.index(("--dev-bind", "/dev")) < order.index(("--tmpfs", "/dev/shm"))
    request = replace(request, font_cache=True, interfaces=frozenset({"desktop"}))
    arguments, _ = build(request, listings.get, exists.__contains__)
    assert ("--ro-bind", "/var/cache/fontconfig") in pairs(arguments)


def test_interfaces_include_plugs_named_after_them():
    info = snap_meta.parse(
        "name: a\napps:\n  a:\n    command: a\n    plugs: [desktop, dot-config]\n"
        "plugs:\n  dot-config:\n    interface: personal-files\n"
        "    write: [$HOME/.config/a/settings, $HOME/../etc, /etc/x]\n"
    )
    assert snap_meta.interfaces(info) == {"desktop", "personal-files"}
    assert snap_meta.personal_directories(info, "/home/u") == ["/home/u/.config/a"]


def test_nvidia_drivers_are_exposed_like_snapd_does(tmp_path):
    listings = dict(HOST)
    listings["/usr/lib64"] = [Entry("libnvidia-glcore.so.1", "f"), Entry("libz.so.1", "f")]
    exists = EXISTS | {"/sys/module/nvidia"}
    arguments, _ = build(request_for(tmp_path), listings.get, exists.__contains__)
    assert "/var/lib/snapd/lib/gl/libnvidia-glcore.so.1" in arguments
    assert "/var/lib/snapd/lib/gl/libz.so.1" not in arguments


def test_environment_follows_snap_exec_order_and_expansion():
    info, tx = installed(
        "name: a\nenvironment:\n  A: one\n  B: $A-two\napps:\n  a:\n    command: bin/a\n"
        "    environment:\n      B: $B-three\n      C: ${SNAP}/lib:$HOST_VALUE\n"
    )
    env, variables = snap.environment(
        info, info.app("a"), tx, {"HOME": "/home/u", "HOST_VALUE": "h"}, 1000
    )
    assert env["B"] == "one-two-three"
    assert env["C"] == "/snap/a/x1/lib:h"
    assert env["HOME"] == "/home/u/snap/a/x1"
    assert env["SNAP_REAL_HOME"] == "/home/u"
    assert env["XDG_RUNTIME_DIR"] == "/run/user/1000/snap.a"
    assert env["PATH"].startswith("/snap/a/x1/usr/sbin:")


def test_classic_snaps_keep_the_real_home():
    info, tx = installed("name: c\nconfinement: classic\napps:\n  c:\n    command: bin/c\n")
    env, _variables = snap.environment(info, info.app("c"), tx, {"HOME": "/home/u"}, 1000)
    assert env["HOME"] == "/home/u" and "XDG_RUNTIME_DIR" not in env


def test_command_chain_and_arguments_like_snap_exec():
    info, tx = installed(
        "name: a\napps:\n  a:\n    command: bin/a --rev $SNAP_REVISION $UNSET\n"
        "    command-chain: [snap/command-chain/desktop-launch]\n"
    )
    env, _variables = snap.environment(info, info.app("a"), tx, {"HOME": "/home/u"}, 1000)
    assert snap.command(info, info.app("a"), env, ["file name"]) == [
        "/snap/a/x1/snap/command-chain/desktop-launch",
        "/snap/a/x1/bin/a",
        "--rev",
        "x1",
        "file name",
    ]


def test_content_slots_are_mounted_at_the_plug_target(tmp_path):
    info, _tx = installed(
        "name: a\napps:\n  a:\n    command: a\nplugs:\n  themes:\n    interface: content\n"
        "    target: $SNAP/data-dir/themes\n    default-provider: gtk-common-themes\n"
    )
    provider = tmp_path / "gtk"
    (provider / "meta").mkdir(parents=True)
    (provider / "share/themes/Adwaita").mkdir(parents=True)
    (provider / "share/themes/Yaru").mkdir(parents=True)
    (provider / "meta/snap.yaml").write_text(
        "name: gtk-common-themes\nslots:\n  themes:\n    interface: content\n"
        "    source:\n      read:\n      - $SNAP/share/themes/Adwaita\n"
        "      - $SNAP/share/themes/Yaru\n"
    )
    mounts = snap.content_mounts(
        info,
        {"gtk-common-themes": Mount("gtk-common-themes", "5", str(provider))},
        {"SNAP": "/snap/a/x1", "SNAP_DATA": "/var/snap/a/x1", "SNAP_COMMON": "/var/snap/a/c"},
    )
    assert mounts == (
        ("/snap/a/x1/data-dir/themes/Adwaita", str(provider / "share/themes/Adwaita")),
        ("/snap/a/x1/data-dir/themes/Yaru", str(provider / "share/themes/Yaru")),
    )


def test_content_slot_paths_without_a_variable_are_inside_the_provider(tmp_path):
    # gnome-core26 shares itself with "read: [/]"; snapd reads that as $SNAP.
    info, _tx = installed(
        "name: a\napps:\n  a:\n    command: a\nplugs:\n  gnome-core26:\n"
        "    interface: content\n    target: $SNAP/gnome-platform\n"
        "    default-provider: gnome-core26\n"
    )
    provider = tmp_path / "gnome"
    (provider / "meta").mkdir(parents=True)
    (provider / "command-chain").mkdir()
    (provider / "meta/snap.yaml").write_text(
        "name: gnome-core26\nslots:\n  gnome-core26:\n    interface: content\n    read:\n    - /\n"
    )
    variables = {"SNAP": "/snap/a/x1", "SNAP_DATA": "/var/snap/a/x1", "SNAP_COMMON": "/c"}
    providers = {"gnome-core26": Mount("gnome-core26", "5", str(provider))}
    assert snap.content_mounts(info, providers, variables) == (
        ("/snap/a/x1/gnome-platform", str(provider)),
    )
    # Relative paths too, but never outside the provider, nor its data folders.
    for read, expected in (
        ("command-chain", (("/snap/a/x1/gnome-platform", str(provider / "command-chain")),)),
        ("../../etc", ()),
        ("$SNAP_DATA/x", ()),
    ):
        (provider / "meta/snap.yaml").write_text(
            "name: gnome-core26\nslots:\n  gnome-core26:\n    interface: content\n"
            f"    read:\n    - '{read}'\n"
        )
        assert snap.content_mounts(info, providers, variables) == expected, read


def test_declaring_system_files_mounts_or_docs_does_not_refuse_a_snap():
    info = snap_meta.parse(FIREFOX_PLUGS)
    assert snap_meta.refusal(info, "x86_64") == ""
    assert snap_meta.limitations(info) == []
    granted, invalid = snap_meta.system_files(info)
    assert granted == (
        ("/etc/firefox", False),
        ("/var/lib/snapd/hostfs/usr/share/hunspell", False),
    )
    assert invalid == ()


def test_system_files_asked_for_writing_stay_read_only_and_say_so():
    text = FIREFOX_PLUGS.replace("read: [/etc/firefox]", "write: [/etc/firefox, /run/thing]")
    info = snap_meta.parse(text)
    assert snap_meta.read_only_requests(info) == ("/etc/firefox",)  # /run is writable.
    (message,) = snap_meta.limitations(info)
    assert "/etc/firefox" in message and "read-only" in message


@pytest.mark.parametrize(
    "path",
    [
        "etc/relative",
        "/etc/../shadow",
        "/etc/./x",
        "/etc//x",
        "/etc/x/",
        "/etc/x@",
        "/etc/*",
        "/etc/fire{fox,bird}",
        "/etc/@{HOME}",
        "/etc/a^b",
        "$HOME/x",
        "/home/$HOME/x",
        "~/x",
        "/etc/~x",
        "/" + "x" * 600,
    ],
)
def test_system_files_snapd_would_refuse_refuse_the_snap(path):
    text = FIREFOX_PLUGS.replace("read: [/etc/firefox]", f"read: ['{path}']")
    assert "would not accept" in snap_meta.refusal(snap_meta.parse(text), "x86_64")


def test_system_files_are_shown_read_only_without_following_the_computers_links(tmp_path):
    import dataclasses

    request = request_for(tmp_path)
    (tmp_path / "base/etc/alt").symlink_to("/usr/alt")
    request = dataclasses.replace(
        request,
        system_files=(
            "/etc/firefox",
            "/etc/linked",
            "/etc/through/policies.json",
            "/etc/deep/conf/x.conf",
            "/etc/alt/conf",
            "/etc/missing",
        ),
    )
    listings = {
        **HOST,
        "/etc": [
            Entry("firefox", "d"),
            Entry("linked", "l", "/var/home/user/secret"),
            Entry("through", "l", "../usr/lib/ff"),
            Entry("deep", "d"),
            Entry("alt", "d"),
        ],
        "/etc/deep": [Entry("conf", "d")],
        "/etc/deep/conf": [Entry("x.conf", "f")],
        "/etc/alt": [Entry("conf", "d")],
    }
    arguments = build(request, listings.get, EXISTS.__contains__)[0]
    order = pairs(arguments)
    assert ("--ro-bind", "/etc/firefox") in order
    assert ("--ro-bind", "/etc/deep/conf/x.conf") in order
    # Links stay links, resolved inside the snap's view: never the computer's target.
    assert ("--symlink", "/etc/linked") in order
    assert ("--symlink", "/etc/through") in order
    assert "/var/home/user/secret" not in [
        arguments[i + 1] for i, a in enumerate(arguments) if a == "--ro-bind"
    ]
    destinations = [d for _o, d in order if d]
    assert "/etc/through/policies.json" not in destinations
    # A link of the base in the way does not move the path elsewhere.
    assert not [d for d in destinations if d.startswith(("/usr/alt", "/etc/alt/"))]
    assert "/etc/missing" not in destinations
    assert not [o for o, d in order if o == "--bind" and d and d.startswith("/etc")]


def test_snapctl_mount_never_reports_a_mount_it_did_not_make(tmp_path):
    from multipak.snap import ctl as snap_ctl

    info = snap_meta.parse(FIREFOX_PLUGS)
    state = snap_ctl.State(tmp_path / "state")
    for request in (
        ["mount", "-o", "ro,bind", "/usr/share/hunspell", "/var/snap/browser/common/h"],
        ["umount", "/var/snap/browser/common/h"],
    ):
        code, text = snap_ctl.answer(request, info, state)
        assert code != 0 and "nothing was changed" in text
    log = (tmp_path / "state/unsupported.log").read_text().splitlines()
    assert len(log) == 2


@_apply(needs_bubble)
def test_the_bubble_keeps_what_a_browser_sandbox_needs(store, local_store):
    from multipak.engine import Engine
    from multipak.metadata import inspect_package
    from multipak.snap import ctl as snap_ctl

    if subprocess.run(["unshare", "--user", "true"], capture_output=True).returncode:
        pytest.skip("this computer does not allow user namespaces")
    engine = Engine(store, threading.Event())
    tx = engine.install_snap(inspect_package(local_store / "browser.snap", engine.runner))
    assert tx.status == "installed" and tx.limitations
    info, state = snap._context(store, tx)
    channel = snap_ctl.channel_directory(store.snap_directory(tx.id))
    with snap_ctl.Server(channel, info, state):
        options, argv = snap.plan_launch(store, tx, "run", [], channel=channel)
        result = subprocess.run(["bwrap", *options, "--", *argv], capture_output=True, text=True)
    lines = result.stdout.splitlines()
    # Firefox's own sandbox makes user namespaces and installs a seccomp filter: the
    # bubble must allow the first and must not have taken the second already.
    assert "NESTED-UID:0" in lines, result.stderr
    assert "Seccomp:0" in lines
    assert "SYSTEM-FILE-READ" in lines and "SYSTEM-FILE-READ-ONLY" in lines
    assert "MOUNT-REFUSED" in lines and "NOTHING-MOUNTED" in lines
    assert "nothing was changed" in result.stderr


def test_system_packages_doc_shows_the_computers_documentation_read_only(tmp_path):
    import dataclasses

    plain_request = request_for(tmp_path)
    request = dataclasses.replace(plain_request, interfaces=frozenset({"system-packages-doc"}))
    listings = {**HOST, "/usr/share": [Entry("doc", "d"), Entry("man", "d")]}
    exists = EXISTS | {"/usr/share/doc", "/usr/share/man"}
    order = pairs(build(request, listings.get, exists.__contains__)[0])
    assert ("--ro-bind", "/usr/share/doc") in order and ("--ro-bind", "/usr/share/man") in order
    plain = pairs(build(plain_request, listings.get, exists.__contains__)[0])
    assert ("--ro-bind", "/usr/share/doc") not in plain


def test_system_files_snapd_accepts_are_accepted():
    for path in ("/opt/My App (2)", "/etc/fire-fox.d/policies.json", "/var/lib/a,b=c"):
        text = FIREFOX_PLUGS.replace("read: [/etc/firefox]", f"read: ['{path}']")
        assert snap_meta.refusal(snap_meta.parse(text), "x86_64") == "", path


@_apply(needs_bubble)
def test_a_system_file_the_base_lacks_can_be_mounted(tmp_path):
    # The base has /etc/ld.so.conf.d but not the computer's file in it: the folder is
    # read-only, so its mount point must be prepared, or bubblewrap refuses to start.
    from multipak.snap.sandbox import local_entries

    host = Path("/etc/ld.so.conf.d")
    files = sorted(p.name for p in host.iterdir() if p.is_file()) if host.is_dir() else []
    if not files:
        pytest.skip("this computer has no /etc/ld.so.conf.d files")
    wanted = f"/etc/ld.so.conf.d/{files[0]}"
    base = tmp_path / "base"
    minimal_base(base)
    (base / "etc/ld.so.conf.d").mkdir(parents=True, exist_ok=True)
    (base / "etc/ld.so.conf.d/base.conf").write_text("base\n")
    app = tmp_path / "app"
    (app / "meta").mkdir(parents=True)
    for name in ("data", "common", "home"):
        (tmp_path / name).mkdir()
    request = Request(
        snap=Mount("hello", "x1", str(app)),
        base=Mount("core24", "7", str(base)),
        classic=False,
        providers=(),
        content=(),
        layouts=(),
        data=str(tmp_path / "data"),
        common=str(tmp_path / "common"),
        uid=os.getuid(),
        home=str(tmp_path / "home"),
        environment=(("PATH", "/usr/bin"),),
        argv=(),
        workdir="/",
        system_files=(wanted,),
    )
    arguments, _ = build(request, local_entries, os.path.lexists)
    script = f"cat {wanted} > /dev/null && cat /etc/ld.so.conf.d/base.conf"
    result = subprocess.run(
        ["bwrap", *arguments, "--", "/usr/bin/sh", "-c", script], capture_output=True, text=True
    )
    assert (result.returncode, result.stdout) == (0, "base\n"), result.stderr


def test_system_files_need_lists_of_paths_as_snapd_requires():
    for plug in (
        "  f:\n    interface: system-files\n    read: /etc/firefox\n",
        "  f:\n    interface: system-files\n",
        "  f:\n    interface: system-files\n    write: [[/etc/x]]\n",
    ):
        text = f"name: a\napps:\n  a:\n    command: a\n    plugs: [f]\nplugs:\n{plug}"
        assert "would not accept" in snap_meta.refusal(snap_meta.parse(text), "x86_64"), plug
    bare = "name: a\napps:\n  a:\n    command: a\n    plugs: [system-files]\n"
    assert "would not accept" in snap_meta.refusal(snap_meta.parse(bare), "x86_64")


def test_layout_sources_are_never_created_through_a_link(tmp_path):
    data = tmp_path / "data"
    (data / "inner").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (data / "out").symlink_to(outside)
    assert snap._without_links(data, data / "inner/new/deeper")
    assert not snap._without_links(data, data / "out/new")
    assert not snap._without_links(data, tmp_path / "elsewhere")


def test_content_paths_at_the_same_target_are_renamed_as_snapd_does(tmp_path):
    # Without "source:", every path goes at the target; snapd then renames the later
    # ones target-2, target-3 (interfaces/mount/spec.go, unclashMountEntries).
    info, _tx = installed(
        "name: a\napps:\n  a:\n    command: a\nplugs:\n  lib:\n    interface: content\n"
        "    target: $SNAP/lib\n    default-provider: libs\n"
    )
    provider = tmp_path / "libs"
    for name in ("one", "two", "three"):
        (provider / name).mkdir(parents=True)
    (provider / "meta").mkdir()
    (provider / "meta/snap.yaml").write_text(
        "name: libs\nslots:\n  lib:\n    interface: content\n"
        "    read: [$SNAP/one, $SNAP/two, $SNAP/one, $SNAP/three]\n"
    )
    variables = {"SNAP": "/snap/a/x1", "SNAP_DATA": "/var/snap/a/x1", "SNAP_COMMON": "/c"}
    mounts = snap.content_mounts(info, {"libs": Mount("libs", "5", str(provider))}, variables)
    assert mounts == (
        ("/snap/a/x1/lib", str(provider / "one")),
        ("/snap/a/x1/lib-2", str(provider / "two")),
        ("/snap/a/x1/lib-3", str(provider / "three")),
    )


def test_folders_that_only_hold_mounts_are_open_to_system_users(tmp_path):
    from multipak.snap.sandbox import Plan

    plan = Plan(lambda path: None)
    plan.set("/snap/users/1", "local", str(tmp_path))
    plan.set("/snap/users/current", "symlink", "1")
    arguments = plan.arguments()
    # Made by MultiPak, 0755, before what is mounted in it; not by bubblewrap, 0700.
    assert arguments.index("/snap/users") < arguments.index("/snap/users/1")
    index = arguments.index("/snap/users")
    assert arguments[index - 1] == "--dir" and arguments[index - 3 : index - 1] == [
        "--dir",
        "/snap",
    ]
    if shutil.which("bwrap") and Path("/usr/bin/stat").exists():
        host = ["--ro-bind", "/usr", "/usr"]
        for name in ("bin", "lib", "lib64"):
            if os.path.islink(f"/{name}"):
                host += ["--symlink", os.readlink(f"/{name}"), f"/{name}"]
            elif os.path.isdir(f"/{name}"):
                host += ["--ro-bind", f"/{name}", f"/{name}"]
        result = subprocess.run(
            ["bwrap", *arguments, *host, "--", "/usr/bin/stat", "-c", "%a", "/snap/users"],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            assert result.stdout == "755\n"
