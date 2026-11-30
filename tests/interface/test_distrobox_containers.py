# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Confirmed container operations serialize with other manager work."""

from types import SimpleNamespace

from support.qt import ManualWorker

from multipak.kirigami import distrobox_containers as module
from multipak.kirigami.manager import Manager


def test_changed_apps_are_not_removed(store, monkeypatch):
    controller = module.DistroboxContainers(store, worker_factory=ManualWorker)
    controller._rows = [dict(id="c" * 64, apps=[dict(id="a" * 32)])]
    controller.act("c" * 64, "remove", [], False)
    assert controller.hasError and controller.worker is None


def test_manager_blocks_other_work_during_container_action(store, monkeypatch):
    manager = Manager(store, worker_factory=ManualWorker)
    manager.distrobox._rows = [dict(id="c" * 64, apps=[])]
    monkeypatch.setattr(module.dashboard, "applications", lambda *args: [])
    monkeypatch.setattr(module.dashboard, "act", lambda *args: [])
    manager.distrobox.act("c" * 64, "stop", [], False)
    assert manager.busy and not manager.canClose
    manager.distrobox.worker.complete()
    assert not manager.busy and manager.canClose


def test_apps_changed_after_confirmation_block_worker(store, monkeypatch):
    controller = module.DistroboxContainers(store, worker_factory=ManualWorker)
    controller._rows = [dict(id="c" * 64, apps=[])]
    monkeypatch.setattr(
        module.dashboard, "applications", lambda *args: [SimpleNamespace(id="a" * 32)]
    )
    controller.act("c" * 64, "remove", [], False)
    controller.worker.complete()
    assert controller.hasError and "application list changed" in controller.status


def test_container_names_are_sorted_together_and_keep_action_identity(store):
    manager = Manager(store, preview=True)
    manager.android._rows = [dict(id="androida", label="Zulu"), dict(id="androidb", label="Beta")]
    manager.distrobox._rows = [dict(id="c" * 64, label="alpha"), dict(id="d" * 64, label="Gamma")]
    manager.android.changed.emit()
    assert [item["row"]["label"] for item in manager.containerRows] == [
        "alpha",
        "Beta",
        "Gamma",
        "Zulu",
    ]
    assert [(item["kind"], item["index"]) for item in manager.containerRows] == [
        ("distrobox", 0),
        ("android", 1),
        ("distrobox", 1),
        ("android", 0),
    ]
    signals = []
    manager.containerRowsChanged.connect(lambda: signals.append(True))
    manager.android._status = "Working"
    manager.android.changed.emit()
    assert not signals
    manager.distrobox._rows = [dict(id="c" * 64, label="Omega")]
    manager.distrobox.changed.emit()
    assert [item["row"]["label"] for item in manager.containerRows] == ["Beta", "Omega", "Zulu"]
    assert len(signals) == 1


def test_custom_container_names_share_the_installation_rules(store):
    from multipak.containers.environment_choices import custom_name_error
    from multipak.kirigami.distrobox_containers import DistroboxContainers

    controller = DistroboxContainers(store, preview=True)
    for name in ("", "ápp", ".apps", "MultiPak-Fedora-45", "a" * 64, "My-apps"):
        assert controller.nameError(name) == custom_name_error(name)
        assert controller.validName(name) is (not custom_name_error(name))


def test_application_cards_use_launcher_name_and_keep_missing_shortcuts_listed(store):
    from PySide6.QtWidgets import QApplication

    from multipak.models import Transaction

    application = QApplication.instance() or QApplication([])
    assert application is not None
    tx = Transaction("a" * 32, "Apps", "ubuntu", "chatgpt", "1", "deb", "hash", status="installed")
    name = f"multipak-{tx.id}-0.desktop"
    tx.launchers = [name]
    store.save(tx)
    launcher = store.launcher(tx, name)
    launcher.write_text("[Desktop Entry]\nName=ChatGPT (Apps)\nIcon=application-x-executable\n")
    controller = module.DistroboxContainers(store, preview=True)
    controller._rows = [dict(id="c" * 64, apps=[dict(id=tx.id, name="chatgpt", version="1")])]
    assert controller.rows[0]["apps"][0]["name"] == "ChatGPT"
    assert controller.rows[0]["apps"][0]["icon"]
    launcher.unlink()
    assert controller.rows[0]["apps"][0]["id"] == tx.id
    assert controller.rows[0]["apps"][0]["name"] == "chatgpt"


def test_recreate_shortcut_serializes_with_other_manager_operations(store, monkeypatch):
    manager = Manager(store, worker_factory=ManualWorker)
    calls = []
    monkeypatch.setattr(
        module.dashboard,
        "recreate_shortcuts",
        lambda engine, container, tx: calls.append((container, tx)) or [],
    )
    manager.distrobox.recreateShortcut("c" * 64, "a" * 32)
    assert manager.busy and not manager.canClose
    manager.distrobox.worker.complete()
    assert calls == [("c" * 64, "a" * 32)]
    assert not manager.busy
