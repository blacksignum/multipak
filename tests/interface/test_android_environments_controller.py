# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Route Android manager actions through actual controller signals and state."""

import pytest
from support.qt import ManualWorker

from multipak.kirigami import android_environments as module
from multipak.models import Transaction


@pytest.fixture
def controller(qt_app, store, monkeypatch):
    rows = [
        {"id": "androida", "label": "Games", "can_stop": True},
        {"id": "androidb", "label": "Work", "can_stop": False},
    ]
    monkeypatch.setattr(module.environments, "discover_with_status", lambda _: rows)
    value = module.AndroidEnvironments(store, worker_factory=ManualWorker)
    value.refresh()
    value.worker.complete()
    assert value.rows == rows and not value.busy
    return value


@pytest.mark.parametrize(
    "action,expected",
    [
        ("open", ["ready", "show-full-ui"]),
        ("start", ["ready"]),
        ("stop", ["stop"]),
        ("restart", ["stop", "ready"]),
    ],
)
def test_actions_target_only_the_requested_instance(controller, monkeypatch, action, expected):
    calls = []

    class Android:
        def __init__(self, runner, identifier):
            assert identifier == "androidb"

        def stop(self):
            calls.append("stop")

        def ready(self, progress):
            calls.append("ready")

        def command(self, value):
            calls.append(value)

    monkeypatch.setattr(module.environments, "InstanceWaydroid", Android)
    controller.actOn("androidb", action)
    assert controller.busy and not controller.canAct
    controller.worker.complete()
    assert calls == expected and not controller.busy
    assert not controller.hasError


def test_unknown_instance_or_action_runs_nothing(controller):
    controller.actOn("missing", "open")
    controller.actOn("androida", "erase-everything")
    assert controller.worker is None


@pytest.mark.parametrize("updated", [False, True])
def test_update_reports_the_confirmed_result(controller, monkeypatch, updated):
    calls = []
    monkeypatch.setattr(
        module.environments,
        "upgrade",
        lambda runner, identifier, **kw: calls.append(identifier) or updated,
    )
    controller.updateInstance("androida")
    assert not controller.canCancel
    controller.worker.complete()
    assert calls == ["androida"]
    assert ("already up to date" in controller.status) is not updated
    assert not controller.hasError


@pytest.mark.parametrize("delete_data", [False, True])
def test_removal_keeps_other_instances_records_and_shortcuts(
    controller, store, monkeypatch, delete_data
):
    calls = []
    for token, identifier in [("a", "androida"), ("b", "androidb")]:
        tx = Transaction(
            token * 32,
            "Android",
            "",
            "Demo",
            "1",
            "android",
            "hash",
            method="waydroid",
            status="installed",
            android_instance_id=identifier,
            launchers=["multipak-" + token * 32 + "-demo.desktop"],
        )
        store.save(tx)
        store.launcher(tx, tx.launchers[0]).write_text("keep or remove only with this instance")
    monkeypatch.setattr(
        module.environments,
        "remove",
        lambda runner, identifier, **kw: calls.append((identifier, kw)),
    )
    controller.removeInstance("androida", delete_data)
    controller.worker.complete()
    assert calls == [("androida", {"delete_data": delete_data})]
    assert [tx.android_instance_id for tx in store.transactions()] == ["androidb"]
    assert not (store.applications / ("multipak-" + "a" * 32 + "-demo.desktop")).exists()
    assert (store.applications / ("multipak-" + "b" * 32 + "-demo.desktop")).exists()


def test_failed_removal_preserves_records_for_retry(controller, store, monkeypatch):
    tx = Transaction(
        "a" * 32,
        "Android",
        "",
        "Demo",
        "1",
        "android",
        "hash",
        method="waydroid",
        status="installed",
        android_instance_id="androida",
    )
    store.save(tx)

    def fail(*_, **kw):
        raise RuntimeError("container is busy")

    monkeypatch.setattr(module.environments, "remove", fail)
    controller.removeInstance("androida", False)
    controller.worker.complete()
    assert controller.hasError and "container is busy" in controller.status
    assert [item.id for item in store.transactions()] == [tx.id]


def test_preferences_go_to_the_selected_instance(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(
        module.environments, "set_keyboard", lambda runner, *args: calls.append(args)
    )
    controller.setKeyboard("androidb", True)
    controller.worker.complete()
    monkeypatch.setattr(module.environments, "set_keep_ready", lambda *args: calls.append(args))
    controller.setKeepReady("androida", False)
    controller.worker.complete()
    assert calls == [("androidb", True), ("androida", False, "Games")]


@pytest.mark.parametrize("failure", [False, True])
def test_sending_files_updates_progress_and_reports_completion(
    controller, monkeypatch, tmp_path, failure
):
    path = tmp_path / "file with spaces.txt"
    path.write_text("data")

    def send(runner, identifier, paths, progress):
        assert identifier == "androida" and paths == [str(path)]
        progress(2, 4, path.name)
        assert controller.sending["progress"] == 0.5
        if failure:
            raise OSError("Android disconnected")

    from PySide6.QtCore import QUrl

    monkeypatch.setattr(module.environments, "send_files", send)
    controller.sendFiles("androida", [QUrl.fromLocalFile(str(path))])
    worker = controller._send_worker
    controller.sendFiles("androidb", [str(path)])
    assert controller._send_worker is worker
    worker.complete()
    assert not controller.sending["busy"]
    assert controller.sending["done"] is not failure
    assert ("Android disconnected" in controller.sending["error"]) is failure


def test_cancelling_a_send_does_not_claim_success(controller, monkeypatch):
    monkeypatch.setattr(module.environments, "send_files", lambda *_: None)
    controller.sendFiles("androida", [])
    worker = controller._send_worker
    controller.cancelSend()
    assert worker.cancel_requested.is_set()
    worker.complete()
    assert not controller.sending["done"] and not controller.sending["busy"]


def test_old_statistics_are_discarded_after_a_new_operation(controller, monkeypatch):
    sample = {"androida": {"usage": 0, "timestamp": 1.0, "memory": 1024, "frozen": False}}
    monkeypatch.setattr(module.android_stats, "sample", lambda *_: sample)
    controller.refreshStats()
    old = controller._stats_worker
    controller.refresh()
    old.complete()
    assert controller._stats == {}
    controller.worker.complete()
    controller.refreshStats()
    controller._stats_worker.complete()
    assert controller._stats["androida"]["cpu"] == "—"
    assert "memory" in controller._stats["androida"]


def test_preview_never_starts_an_android_operation(qt_app, store):
    controller = module.AndroidEnvironments(store, worker_factory=ManualWorker, preview=True)
    controller.create("android-13", "Games")
    controller.sendFiles("androida", ["file:///tmp/file"])
    assert controller.worker is None and controller._send_worker is None
    assert "preview" in controller.status
