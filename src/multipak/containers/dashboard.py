# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Discover and operate only on Distrobox containers owned by MultiPak."""

import json
import re
from pathlib import Path

from multipak import host
from multipak.containers import manager
from multipak.containers.environments import OWNER_LABEL, read_os_release
from multipak.localization import tr
from multipak.process import Cancelled


def applications(store, identifier):
    return [
        tx
        for tx in store.transactions()
        if manager._uses_container(tx) and tx.container_id == identifier
    ]


def discover(engine):
    if not host.which("podman"):
        return []
    rows = json.loads(
        engine.runner.run(
            ["podman", "ps", "--all", "--filter", "label=manager=distrobox", "--format", "json"],
            timeout=30,
        )
    )
    result = []
    for row in rows:
        identifier = row.get("Id", "")
        if not re.fullmatch(r"[0-9a-f]{64}", identifier):
            continue
        data = json.loads(engine.runner.run(["podman", "inspect", identifier], timeout=30))[0]
        labels = data.get("Config", {}).get("Labels") or {}
        owner = labels.get(OWNER_LABEL, "")
        if labels.get("manager") != "distrobox" or not re.fullmatch(r"[0-9a-f]{32}", owner):
            continue
        name = data.get("Name", "").removeprefix("/")
        candidate = manager.ManagedContainer(name, identifier, owner)
        if not candidate.valid():
            continue
        record = manager.read_record(engine.store, name)
        if record is not None and (record.container_id != identifier or record.owner_id != owner):
            continue
        apps = applications(engine.store, identifier)
        try:
            release = read_os_release(engine.runner, name)
            # "Ubuntu 26.04", like the Android cards; PRETTY_NAME is often long.
            version = (
                " ".join(filter(None, (release.get("NAME"), release.get("VERSION_ID"))))
                if release.get("NAME")
                else release.get("PRETTY_NAME", "")
            )
        except Cancelled:
            raise
        except (OSError, RuntimeError, ValueError, TimeoutError) as error:
            engine._log(str(error))
            version = ""
        state = data.get("State", {}).get("Status", "unknown")
        managed_home = record.managed_home if record else False
        # Containers created without a home of their own (the AppImage one) use the user's.
        home = engine.store.environment_directory(name) / "home" if managed_home else Path.home()
        result.append(
            dict(
                id=identifier,
                label=name,
                version=version or tr("Distrobox container"),
                release=version,
                home=str(home),
                state=state,
                state_label=tr("Running")
                if state == "running"
                else (
                    tr("Stopped")
                    if state in ("exited", "created", "stopped")
                    else tr("Status unavailable")
                ),
                managed_home=managed_home,
                image=data.get("ImageName", ""),
                apps=[
                    dict(id=tx.id, name=tx.package_name, version=tx.package_version) for tx in apps
                ],
            )
        )
    return sorted(result, key=lambda item: item["label"].casefold())


def verified(engine, identifier):
    row = next((row for row in discover(engine) if row["id"] == identifier), None)
    if row is None:
        raise ValueError(tr("The container identity or ownership has changed. It will be kept."))
    data = json.loads(engine.runner.run(["podman", "inspect", identifier], timeout=30))[0]
    owner = data["Config"]["Labels"][OWNER_LABEL]
    container = manager.ManagedContainer(row["label"], identifier, owner, row["managed_home"])
    record = manager.read_record(engine.store, container.name)
    if record is None:
        manager.save_record(engine.store, container)
    elif record != container:
        raise ValueError(tr("Could not verify container ownership."))
    if manager._inspect(engine.runner, container) is None:
        raise ValueError(
            tr("The container is no longer available. Reload the list before updating.")
        )
    return container


def act(engine, identifier, action, confirmed_apps=None):
    if action not in ("start", "stop", "restart", "update"):
        raise ValueError(tr("Invalid container action."))
    with engine.store.lock():
        container = verified(engine, identifier)
        if confirmed_apps is not None and sorted(confirmed_apps) != sorted(
            tx.id for tx in applications(engine.store, identifier)
        ):
            raise ValueError(tr("The application list changed. Refresh and try again."))
        if action == "update":
            # The caller already holds the same operation lock as other installations.
            from multipak.updates import _update, upgrade_command

            _update(engine, container.name, upgrade_command(container.name))
        else:
            arguments = ["podman", action]
            if action != "start":
                arguments += ["--time", "10"]
            engine.runner.run([*arguments, identifier], timeout=120)
    return discover(engine)


def remove(engine, identifier, delete_home, confirmed_apps, container_name):
    with engine.store.lock():
        container = manager.read_record(engine.store, container_name)
        if container is None:
            container = verified(engine, identifier)
        if container.container_id != identifier:
            raise ValueError(
                tr("The container identity or ownership has changed. It will be kept.")
            )
    manager.remove_container(
        engine, container, remove_home=delete_home, confirmed_applications=confirmed_apps
    )
    return discover(engine)


def sample(engine, rows):
    identifiers = [row["id"] for row in rows if row["state"] == "running"]
    if not identifiers:
        return {}
    data = json.loads(
        engine.runner.run(
            ["podman", "stats", "--no-stream", "--format", "json", *identifiers], timeout=15
        )
    )
    result = {}
    for entry in data:
        short = entry.get("ContainerID", entry.get("ID", entry.get("id", "")))
        matches = [
            identifier for identifier in identifiers if short and identifier.startswith(short)
        ]
        if len(matches) == 1:
            result[matches[0]] = dict(
                cpu=str(entry.get("CPUPerc", entry.get("cpu_percent", "—"))),
                memory=str(entry.get("MemUsage", entry.get("mem_usage", "—"))),
            )
    return result


def create(engine, environment, name):
    """Create an empty custom environment using the installer's journal and rollback."""
    import uuid

    from multipak.containers.environment_choices import custom_name_error
    from multipak.models import Transaction

    name = name.replace(" ", "-").strip()
    if error := custom_name_error(name):
        raise ValueError(error)
    if not host.which("distrobox") or not host.which("podman"):
        raise RuntimeError(tr("Install Distrobox and Podman before creating a Linux container."))
    tx = None
    try:
        with engine.store.lock():
            from multipak.containers.environments import container_names

            if name in container_names(engine.runner):
                raise ValueError(
                    tr("A container with that name already exists. Choose another name.")
                )
            tx = Transaction(
                uuid.uuid4().hex,
                name,
                environment.image,
                "",
                "",
                environment.kind,
                "",
                custom_container_name=True,
                managed_home=True,
                environment_id=environment.id,
            )
            engine.tx = tx
            engine.store.save(tx)
            engine._create(environment, engine.store.directory(tx.id), prepare_package=False)
            engine.store.remove_directory(tx)
            engine.tx = None
    except Exception:
        if tx is not None:
            engine.cleanup(tx)
            engine.tx = None
        raise
    return discover(engine)


def recreate_shortcuts(engine, identifier, transaction_id):
    """Recover only this installed package's launchers from its verified container."""
    import os
    from pathlib import Path

    from multipak.integration import guest
    from multipak.integration.desktop import export_desktops, export_icons, save_launcher_icon

    with engine.store.lock():
        container = verified(engine, identifier)
        tx = next(
            (
                tx
                for tx in applications(engine.store, identifier)
                if tx.id == transaction_id and tx.status == "installed"
            ),
            None,
        )
        if tx is None or tx.container != container.name:
            raise ValueError(tr("The application is no longer installed in this container."))
        if tx.method == "appimage":
            from multipak.appimage.installer import _desktop, inspect_appimage

            application = engine.store.appimage_directory(tx.id) / "application.AppImage"
            _desktop(engine.store, tx, inspect_appimage(application, engine.runner))
        else:
            data = json.loads(engine.runner.run(["podman", "inspect", container.container_id]))[0]
            if data.get("State", {}).get("Status") != "running":
                raise ValueError(tr("Start the container before recreating its shortcuts."))
            output = engine.runner.run(
                [
                    "podman",
                    "exec",
                    "--user",
                    str(os.getuid()),
                    container.container_id,
                    "python3",
                    "-c",
                    Path(guest.__file__).read_text(),
                    tx.package_kind,
                    tx.package_name,
                ],
                timeout=60,
            )
            lines = [line for line in output.splitlines() if line.startswith(guest.MARKER)]
            if len(lines) != 1:
                raise ValueError(tr("Could not read the application's shortcuts."))
            payload = json.loads(lines[0][len(guest.MARKER) :])
            if not export_desktops(engine.store, tx, payload["desktops"], log=engine._log):
                raise ValueError(tr("No application shortcut was found."))
            try:
                save_launcher_icon(engine.store, tx, payload)
                export_icons(engine.store, tx)
            except OSError as exc:
                engine._log(str(exc))
        engine.store.save(tx)
    return discover(engine)
