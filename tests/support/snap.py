# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import hashlib
import io
import json
import os
import shutil
import subprocess
import time
from types import SimpleNamespace

import pytest

from multipak.models import Transaction
from multipak.snap import backend as snap
from multipak.snap import meta as snap_meta
from multipak.snap import store as snap_store
from multipak.snap.sandbox import Entry, Mount, Request

FIREFOX = """name: firefox
version: 145.0.1-1
summary: Mozilla Firefox web browser
description: |-
  Firefox is a powerful, extensible web browser.

  Second paragraph: with a colon.
base: core22
apps:
  firefox:
    command: firefox.launcher
    command-chain:
    - snap/command-chain/desktop-launch
    desktop: meta/gui/firefox.desktop
    environment:
      GTK_USE_PORTAL: '1'
      LD_LIBRARY_PATH: ${SNAP_LIBRARY_PATH}:$SNAP/gnome-platform/usr/lib
    plugs:
    - desktop
    - home
  geckodriver:
    command: usr/lib/firefox/geckodriver
    plugs: [network, network-bind]
architectures:
- amd64
confinement: strict
environment:
  SNAP_DESKTOP_RUNTIME: $SNAP/gnome-platform
plugs:
  gnome-42-2204:
    interface: content
    target: $SNAP/gnome-platform
    default-provider: gnome-42-2204
  gtk-3-themes:
    interface: content
    target: $SNAP/data-dir/themes
    default-provider: gtk-common-themes:gtk-3-themes
layout:
  /usr/share/libdrm:
    bind: $SNAP/gnome-platform/usr/share/libdrm
  /usr/lib/x86_64-linux-gnu/webkit2gtk-4.0: {bind: $SNAP/gnome-platform/webkit}
"""


def _with_users(names):
    users = "".join(f"  {name}: shared\n" for name in names)
    return snap_meta.parse(f"name: a\napps:\n  a:\n    command: a\nsystem-usernames:\n{users}")


@pytest.fixture
def subordinate(monkeypatch):
    """A computer with newuidmap and subordinate IDs, as rootless Podman needs."""
    import pwd
    from types import SimpleNamespace

    from multipak import host

    name = pwd.getpwuid(os.getuid()).pw_name
    files = {
        "/etc/subuid": f"other:100000:65536\n{name}:524288:65536\n",
        "/etc/subgid": f"{os.getuid()}:600000:65536\n",
        "/etc/passwd": "root:x:0:0::/root:/bin/sh\nsnap_daemon:x:1:1::/:/bin/sh\n",
        "/etc/group": "root:x:0:\n",
    }

    def run(argv, **_kwargs):
        return SimpleNamespace(stdout=files.get(argv[-1], ""), returncode=0)

    monkeypatch.setattr(host, "run", run)
    monkeypatch.setattr(host, "which", lambda tool: f"/usr/bin/{tool}")
    return files


class Opener:
    def __init__(self, replies):
        self.replies, self.requests = replies, []

    def open(self, request, timeout=None):
        self.requests.append(request)
        reply = self.replies[request.full_url.split("?")[0]]
        return io.BytesIO(reply)


def store_reply(payload, **download):
    return json.dumps(
        {
            "channel-map": [
                {
                    "channel": {"architecture": "amd64", "risk": "stable", "track": "latest"},
                    "revision": 42,
                    "version": "1.0",
                    "base": "core22",
                    "confinement": "strict",
                    "download": {
                        "url": "https://api.snapcraft.io/download/hello_42.snap",
                        "sha3-384": hashlib.sha3_384(payload).hexdigest(),
                        "size": len(payload),
                    }
                    | download,
                }
            ]
        }
    ).encode()


def base_tree(root):
    for name in ("usr/bin", "usr/lib", "usr/share", "etc", "var/lib", "home", "run", "tmp"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "bin").symlink_to("usr/bin")
    (root / "usr/share/doc").mkdir()
    (root / "usr/share/icons").mkdir()
    (root / "meta").mkdir()
    (root / "meta/snap.yaml").write_text("name: core22\ntype: base\n")
    return root


def request_for(tmp_path, *, classic=False, layouts=(), content=()):
    base = base_tree(tmp_path / "base")
    app = tmp_path / "app"
    (app / "meta").mkdir(parents=True)
    return Request(
        snap=Mount("hello", "x1", str(app)),
        base=Mount("core22", "7", str(base)),
        classic=classic,
        providers=(),
        content=content,
        layouts=layouts,
        data=str(tmp_path / "data"),
        common=str(tmp_path / "common"),
        uid=1000,
        home="/var/home/user",
        environment=(("SNAP", "/snap/hello/x1"),),
        argv=(),
        workdir="/var/home/user/snap/hello/x1",
    )


def pairs(arguments):
    """(option, destination) in order, for checking the mount order."""
    result, index = [], 0
    while index < len(arguments):
        option = arguments[index]
        if option in ("--ro-bind", "--bind", "--dev-bind", "--symlink", "--setenv"):
            result.append((option, arguments[index + 2]))
            index += 3
        elif option in ("--tmpfs", "--dir", "--proc", "--chdir"):
            result.append((option, arguments[index + 1]))
            index += 2
        else:
            result.append((option, None))
            index += 1
    return result


HOST = {"/": [Entry("usr", "d"), Entry("home", "l", "var/home"), Entry("var", "d")]}


EXISTS = {"/etc", "/home", "/run", "/var/tmp", "/var/home", "/run/user/1000"}


def installed(info_text, revision="x1"):
    info = snap_meta.parse(info_text)
    tx = Transaction("a" * 32, "", "", info.name, info.version, "snap", "", method="snap")
    tx.snap_revision = revision
    return info, tx


needs_squashfs = pytest.mark.skipif(
    not (shutil.which("mksquashfs") and shutil.which("unsquashfs")),
    reason="squashfs-tools are needed",
)


def make_snap(directory, files, destination):
    for name, (content, mode) in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(mode)
    subprocess.run(
        ["mksquashfs", str(directory), str(destination), "-noappend", "-quiet", "-all-root"],
        check=True,
        capture_output=True,
    )
    return destination


def minimal_base(directory):
    """A base made from this machine's shell, enough to run shell scripts."""
    (directory / "usr/bin").mkdir(parents=True)
    (directory / "usr/lib").mkdir(parents=True)
    for tool in (
        "sh",
        "cat",
        "readlink",
        "test",
        "echo",
        "mkdir",
        "env",
        "mktemp",
        "mkfifo",
        "rm",
        "id",
        "touch",
        "ls",
        "grep",
        "unshare",
        "sed",
        "tr",
        "sleep",
    ):
        found = shutil.which(tool)
        if found:
            shutil.copy(os.path.realpath(found), directory / "usr/bin" / tool)
    libraries = set()
    for tool in (directory / "usr/bin").iterdir():
        result = subprocess.run(["ldd", str(tool)], capture_output=True, text=True)
        for line in result.stdout.splitlines():
            parts = line.split()
            if "=>" in parts and len(parts) > 2 and parts[2].startswith("/"):
                libraries.add(parts[2])
            elif parts and parts[0].startswith("/"):
                libraries.add(parts[0])
    for library in libraries:
        target = directory / library.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(os.path.realpath(library), target)
    for name in ("bin", "lib", "lib64"):
        if not (directory / name).exists():
            (directory / name).symlink_to("usr/" + name if name != "lib64" else "usr/lib64")
    (directory / "usr/lib64").mkdir(exist_ok=True)
    for name in ("dev", "etc", "home", "run", "tmp", "var/lib", "var/tmp", "usr/share"):
        (directory / name).mkdir(parents=True, exist_ok=True)
    (directory / "meta").mkdir()
    (directory / "meta/snap.yaml").write_text("name: core24\ntype: base\n")


@pytest.fixture
def fixtures(tmp_path):
    out = tmp_path / "snaps"
    out.mkdir()
    base_dir = tmp_path / "base"
    minimal_base(base_dir)
    (base_dir / "var/lib/snapd").mkdir(parents=True)
    subprocess.run(
        # Real bases ship device nodes, which only root can create when extracting, and
        # a folder nobody may open (var/lib/snapd/void).
        [
            "mksquashfs",
            str(base_dir),
            str(out / "core24.snap"),
            "-noappend",
            "-quiet",
            "-p",
            "dev/null c 666 root root 1 3",
            "-p",
            "dev/zero c 666 root root 1 5",
            "-p",
            "var/lib/snapd/void d 000 root root",
        ],
        check=True,
        capture_output=True,
    )
    make_snap(
        tmp_path / "platform",
        {
            "meta/snap.yaml": (
                "name: fake-platform\nslots:\n  fake-platform:\n    interface: content\n"
                "    read:\n    - $SNAP/share\n",
                0o644,
            ),
            "share/hello.txt": ("from the platform\n", 0o644),
        },
        out / "fake-platform.snap",
    )
    script = (
        '#!/bin/sh\necho "ARGS:$*"\necho "CHAIN:$CHAINED"\n'
        'cat "$SNAP/platform/hello.txt"\ncat /usr/share/hello-layout/inside.txt\n'
        'test -d /snap/core24/current && echo BASE\necho data > "$SNAP_DATA/file" && echo DATA\n'
    )
    make_snap(
        tmp_path / "app",
        {
            "meta/snap.yaml": (
                "name: hello-multipak\nversion: '1.0'\nbase: core24\napps:\n  hello:\n"
                "    command: bin/hello --flag $SNAP_REVISION\n"
                "    command-chain: [snap/command-chain/launch]\nplugs:\n  platform:\n"
                "    interface: content\n    content: fake-platform\n    target: $SNAP/platform\n"
                "    default-provider: fake-platform\nlayout:\n  /usr/share/hello-layout:\n"
                "    bind: $SNAP/layout-data\n",
                0o644,
            ),
            "bin/hello": (script, 0o755),
            "snap/command-chain/launch": ('#!/bin/sh\nexport CHAINED=yes\nexec "$@"\n', 0o755),
            "layout-data/inside.txt": ("layout file\n", 0o644),
            "platform/.keep": ("", 0o644),
            "meta/gui/hello.desktop": (
                "[Desktop Entry]\nType=Application\nName=Hello\n"
                "Exec=hello-multipak.hello %U\nIcon=${SNAP}/meta/gui/icon.png\n",
                0o644,
            ),
            "meta/gui/icon.png": ("PNG", 0o644),
            # Named icons, as snapd exports them; only snap.<name>.* outside snap.*.
            "meta/gui/icons/hicolor/48x48/apps/snap.hello-multipak.hello.png": ("I", 0o644),
            "meta/gui/icons/hicolor/scalable/apps/snap.hello-multipak.hello.svg": ("<svg/>", 0o644),
            "meta/gui/icons/hicolor/48x48/apps/other.png": ("O", 0o644),
            "meta/gui/icons/hicolor/48x48/apps/snap.firefox.firefox.png": ("F", 0o644),
            "meta/gui/icons/snap.hidden/snap.hello-multipak.x.png": ("H", 0o644),
        },
        out / "hello-multipak.snap",
    )
    hook = (
        "#!/bin/sh\nset -e\nsnapctl set greeting=hello 'nested.answer=42'\n"
        'id -u > "$SNAP_DATA/hook-uid"\necho "$HOME" > "$SNAP_DATA/hook-home"\n'
        'touch "$HOME/made-by-hook"\n'
    )
    configure = '#!/bin/sh\nsnapctl get greeting > "$SNAP_COMMON/configured"\n'
    reader = (
        "#!/bin/sh\nsnapctl get greeting\nsnapctl get nested.answer\n"
        "snapctl is-connected home && echo CONNECTED\n"
        "snapctl install +extra || echo NO-COMPONENTS\n"
    )
    make_snap(
        tmp_path / "hooked",
        {
            "meta/snap.yaml": (
                "name: hooked\nversion: '1'\nbase: core24\napps:\n  read:\n"
                "    command: bin/read\n    plugs: [home]\n  users:\n    command: bin/users\n",
                0o644,
            ),
            "bin/read": (reader, 0o755),
            "bin/users": ("#!/bin/sh\ncat /etc/passwd\n", 0o755),
            "meta/hooks/install": (hook, 0o755),
            "meta/hooks/configure": (configure, 0o755),
        },
        out / "hooked.snap",
    )
    served = (
        "name: served\nversion: '1'\nbase: core24\napps:\n  open:\n    command: bin/web\n"
        "  web:\n    command: bin/web\n    daemon: simple\n    plugs: [network-bind]\n"
        "  cron:\n    command: bin/web\n    daemon: oneshot\n    after: [web]\n"
        "    install-mode: disable\n"
        "  tick:\n    command: bin/web\n    daemon: dbus\n"
    )
    make_snap(
        tmp_path / "served",
        {
            "meta/snap.yaml": (served, 0o644),
            "bin/web": (
                '#!/bin/sh\necho "$SNAP_UID $SNAP_APP_NAME $HOME" > "$SNAP_DATA/ran"\n'
                "snapctl services\n",
                0o755,
            ),
            # Asking from a script waits for the script to end, as with snapd.
            "meta/hooks/configure": ("#!/bin/sh\nsnapctl restart served.web\n", 0o755),
        },
        out / "served.snap",
    )
    kinds = (
        "name: kinds\nversion: '1'\nbase: core24\napps:\n"
        "  forked:\n    command: bin/forked\n    daemon: forking\n"
        "  listener:\n    command: bin/listener\n    daemon: simple\n"
        "    sockets:\n      control:\n        listen-stream: $SNAP_COMMON/control.sock\n"
        "        socket-mode: 0600\n"
        "  mine:\n    command: bin/mine\n    daemon: simple\n    daemon-scope: user\n"
    )
    make_snap(
        tmp_path / "kinds",
        {
            "meta/snap.yaml": (kinds, 0o644),
            # Starts its daemon and returns at once.
            "bin/forked": (
                '#!/bin/sh\n( sleep 1; echo done > "$SNAP_DATA/forked" ) &\nexit 0\n',
                0o755,
            ),
            "bin/listener": (
                "#!/bin/sh\n"
                '[ "$LISTEN_PID" = "$$" ] && [ -S /proc/self/fd/3 ] && '
                'echo "$LISTEN_FDS $LISTEN_FDNAMES" > "$SNAP_COMMON/activated"\n',
                0o755,
            ),
            "bin/mine": ('#!/bin/sh\necho "$SNAP_UID $HOME" > "$SNAP_USER_COMMON/mine"\n', 0o755),
        },
        out / "kinds.snap",
    )
    make_snap(
        tmp_path / "users",
        {
            "meta/snap.yaml": (
                "name: users\nversion: '1'\nbase: core24\napps:\n  list:\n"
                "    command: bin/list\nsystem-usernames:\n  snap_daemon: shared\n",
                0o644,
            ),
            "bin/list": ("#!/bin/sh\ncat /etc/passwd /etc/group\n", 0o755),
        },
        out / "users.snap",
    )
    stopping = (
        "name: stopping\nversion: '1'\nbase: core24\napps:\n"
        "  daemon:\n    command: bin/daemon\n    daemon: simple\n    stop-mode: sighup\n"
        "    stop-command: bin/stop\n    post-stop-command: bin/after\n"
        "    reload-command: bin/reload\n    install-mode: disable\n"
    )
    make_snap(
        tmp_path / "stopping",
        {
            "meta/snap.yaml": (stopping, 0o644),
            # Waits until HUP ends it, as many daemons do.
            "bin/daemon": (
                "#!/bin/sh\n"
                'trap \'echo "got HUP" >> "$SNAP_DATA/log"; exit 0\' HUP\n'
                'touch "$SNAP_DATA/started"\n'
                "while :; do sleep 0.1; done\n",
                0o755,
            ),
            "bin/stop": ('#!/bin/sh\necho stop-command >> "$SNAP_DATA/log"\n', 0o755),
            "bin/after": ('#!/bin/sh\necho post-stop >> "$SNAP_DATA/log"\n', 0o755),
            "bin/reload": ('#!/bin/sh\ntouch "$SNAP_DATA/reloaded"\n', 0o755),
        },
        out / "stopping.snap",
    )
    make_snap(
        tmp_path / "broken",
        {
            "meta/snap.yaml": (
                "name: broken\nversion: '1'\nbase: core24\napps:\n  b:\n    command: b\n",
                0o644,
            ),
            "b": ("#!/bin/sh\n", 0o755),
            "meta/hooks/install": ("#!/bin/sh\necho cannot prepare >&2\nexit 3\n", 0o755),
        },
        out / "broken.snap",
    )
    make_snap(
        tmp_path / "parts",
        {
            "meta/snap.yaml": (
                "name: parts\nversion: '2'\nbase: core24\napps:\n  show:\n"
                "    command: bin/show\ncomponents:\n  extra:\n    type: standard\n"
                "    summary: Extra data\n  more:\n    type: standard\n"
                "  drivers:\n    type: kernel-modules\n",
                0o644,
            ),
            "bin/show": (
                '#!/bin/sh\ncat "$SNAP_COMPONENTS/extra/data.txt"\n'
                'snapctl install +more && cat "$SNAP_COMPONENTS/more/data.txt"\n',
                0o755,
            ),
        },
        out / "parts.snap",
    )
    make_snap(
        tmp_path / "prefs",
        {
            "meta/snap.yaml": (
                "name: prefs\nversion: '1'\nbase: core24\napps:\n  show:\n"
                "    command: bin/show\n    plugs: [gsettings]\n",
                0o644,
            ),
            "bin/show": ('#!/bin/sh\necho "BACKEND:$GSETTINGS_BACKEND"\n', 0o755),
        },
        out / "prefs.snap",
    )
    # Plugs as Firefox declares them: its own sandbox, system files and mount-control.
    browser = (
        "#!/bin/sh\n"
        "unshare --user --map-root-user id -u | sed 's/^/NESTED-UID:/'\n"
        "grep '^Seccomp:' /proc/self/status | tr -d ' \\t'\n"
        "ls /etc/ld.so.conf.d >/dev/null && echo SYSTEM-FILE-READ\n"
        "touch /etc/ld.so.conf.d/x 2>/dev/null || echo SYSTEM-FILE-READ-ONLY\n"
        "snapctl mount -o ro,bind /usr/share/doc $SNAP_COMMON/doc || echo MOUNT-REFUSED\n"
        "test -d $SNAP_COMMON/doc || echo NOTHING-MOUNTED\n"
    )
    make_snap(
        tmp_path / "browser",
        {
            "meta/snap.yaml": (
                "name: browser\nversion: '1'\nbase: core24\napps:\n  run:\n"
                "    command: bin/run\n    plugs: [browser-sandbox, etc-files, mounts, docs]\n"
                "plugs:\n  browser-sandbox:\n    interface: browser-support\n"
                "    allow-sandbox: true\n  etc-files:\n    interface: system-files\n"
                "    read: [/etc/ld.so.conf.d]\n    write: [/etc/ld.so.conf.d]\n"
                "  mounts:\n    interface: mount-control\n    mount:\n"
                "    - what: /usr/share/doc\n      where: $SNAP_COMMON/doc\n"
                "      options: [ro, bind]\n  docs:\n    interface: system-packages-doc\n",
                0o644,
            ),
            "bin/run": (browser, 0o755),
        },
        out / "browser.snap",
    )
    for component in ("extra", "more"):
        make_snap(
            tmp_path / component,
            {
                "meta/component.yaml": (
                    f"component: parts+{component}\ntype: standard\nversion: '1'\n",
                    0o644,
                ),
                "data.txt": (f"{component} data\n", 0o644),
                "meta/hooks/install": (
                    '#!/bin/sh\necho "$SNAP_COMPONENT_NAME" >> "$SNAP_DATA/component-hooks"\n',
                    0o755,
                ),
            },
            out / f"{component}.snap",
        )
    return out


@pytest.fixture
def local_store(monkeypatch, fixtures):
    class Release(SimpleNamespace):
        pass

    monkeypatch.setattr(
        snap_store, "release", lambda name, **_: Release(name=name, revision="7", version="1")
    )
    monkeypatch.setattr(
        snap_store,
        "download",
        lambda release, target, **_: shutil.copy(fixtures / f"{release.name}.snap", target),
    )
    return fixtures


needs_bubble = [
    needs_squashfs,
    pytest.mark.skipif(not shutil.which("bwrap"), reason="bubblewrap is needed"),
    pytest.mark.skipif(os.geteuid() == 0, reason="snaps run as a regular user"),
]


def _apply(marks):
    def decorate(function):
        for mark in reversed(marks):
            function = mark(function)
        return function

    return decorate


FIREFOX_PLUGS = """name: browser
version: '1'
apps:
  run:
    command: bin/run
    plugs: [etc-firefox, hunspell, host-hunspell, system-packages-doc]
plugs:
  etc-firefox:
    interface: system-files
    read: [/etc/firefox]
  hunspell:
    interface: system-files
    read: [/var/lib/snapd/hostfs/usr/share/hunspell]
  host-hunspell:
    interface: mount-control
    mount:
    - what: /usr/share/hunspell
      where: $SNAP_COMMON/host-hunspell
      persistent: true
      options: [ro, bind, noatime, noexec]
"""


WITH_SERVICE = (
    "name: browser\nversion: '1'\napps:\n  browser:\n    command: bin/browser\n"
    "  daemon:\n    command: bin/daemon\n    daemon: simple\n"
)


class FakeSystemd:
    """systemctl and systemd-run as seen from MultiPak: the units that run."""

    def __init__(self, fail=()):
        self.calls, self.active, self.fail = [], set(), set(fail)

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[0] == "systemd-run":
            name = next(item[7:] for item in argv if item.startswith("--unit="))
            timer = any(item.startswith("--on-calendar=") for item in argv)
            name += ".timer" if timer else ".service"
            if name in self.fail:
                return 1, "Failed to start transient service unit\n"
            self.active.add(name)
            return 0, ""
        action, name = argv[2], argv[3]
        if action == "list-units":
            wanted = argv[argv.index("--") + 1 :]
            return 0, "".join(
                f"{item} loaded active running x\n" for item in wanted if item in self.active
            )
        if action == "is-active":
            return (0, "active\n") if name in self.active else (3, "inactive\n")
        if action == "stop":
            # As systemctl: a unit it does not have refuses the whole request;
            # otherwise every unit is stopped that can be and the first error told.
            missing = [item for item in argv[3:] if item not in self.active]
            if len(argv) > 4 and missing:
                return 5, f"Failed to enqueue jobs: Unit {missing[0]} not loaded.\n"
            code, output = 0, ""
            for item in argv[3:]:
                if item in self.fail:
                    code, output = code or 1, output or "Access denied\n"
                    continue
                self.active.discard(item)
            return code, output
        raise AssertionError(argv)


def _served():
    from multipak.models import Transaction

    info = snap_meta.parse(
        "name: served\napps:\n  open:\n    command: bin/open\n"
        "  web:\n    command: bin/web\n    daemon: simple\n    before: [db-sync]\n"
        "  db-sync:\n    command: bin/sync\n    daemon: oneshot\n"
        "  db:\n    command: bin/db\n    daemon: simple\n    before: [web]\n"
        "  cron:\n    command: bin/cron\n    daemon: simple\n    install-mode: disable\n"
        "  tick:\n    command: bin/tick\n    daemon: dbus\n"
    )
    tx = Transaction("a" * 32, "", "", "served", "1", "snap", "", method="snap")
    return tx, info


def _service_script_kills():
    return [line.strip() for line in snap.SERVICE.splitlines() if line.strip().startswith("kill")]


def _retry_control(control):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if snap.send_control(control, "stop TERM"):
            return True
        time.sleep(0.1)
    return False
