# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Installer state transitions through its public actions and worker signals."""

from types import SimpleNamespace

import pytest
from support.qt import ManualWorker, wait_until

from multipak.kirigami.live import LiveInstaller
from multipak.models import ENVIRONMENTS, Package, PackageInspection, Transaction
from multipak.worker import Worker


@pytest.fixture
def assistant(qt_app, store, tmp_path):
    profile = next(p for p in ENVIRONMENTS if p.id == "debian-stable")
    package = Package(tmp_path / "demo.deb", "deb", "Demo", "1", "all")
    controller = LiveInstaller(
        package.path,
        store=store,
        worker_factory=ManualWorker,
        inspector=lambda *_: PackageInspection(package, environments=(profile,)),
    )
    controller.inspect()
    assert controller.state == "loading"
    controller.worker.complete()
    assert controller.state == "ready"
    yield controller
    from PySide6.QtCore import QEvent

    controller._log_timer.stop()
    controller.deleteLater()
    qt_app.sendPostedEvents(None, QEvent.DeferredDelete)
    qt_app.processEvents()


def transaction(status="installed"):
    return Transaction(
        "a" * 32, "MultiPak-Debian-13", "image", "Demo", "1", "deb", "hash", status=status
    )


def test_installation_waits_for_confirmation_and_prevents_duplicate_requests(assistant):
    assistant.requestInstallation()
    worker = assistant.worker
    assert assistant.state == "installing" and assistant.canCancel
    assistant.requestInstallation()
    assert assistant.worker is worker
    calls = []
    worker.engine.install = lambda *args: calls.append(args) or transaction()
    worker.complete()
    assert len(calls) == 1
    assert assistant.state == "success" and assistant.worker is None
    assert assistant.transaction is None


@pytest.mark.parametrize("invalid_result", [None, "installed", transaction("failed")])
def test_success_signal_without_a_confirmed_transaction_is_an_error(assistant, invalid_result):
    assistant.requestInstallation()
    assistant.worker.engine.install = lambda *_: invalid_result
    assistant.worker.complete()
    assert assistant.state == "error"
    assert "without confirming" in assistant.status


def test_failed_installation_can_retry_its_recorded_transaction(assistant):
    assistant.requestInstallation()
    worker, tx = assistant.worker, transaction("failed")

    def fail(*_):
        worker.engine.tx = tx
        raise RuntimeError("download interrupted")

    worker.engine.install = fail
    worker.complete()
    assert assistant.state == "error" and assistant.canRetry
    assert assistant.transaction is tx
    assistant.retry()
    retried = []
    assistant.worker.engine.retry = lambda value: retried.append(value) or transaction()
    assistant.worker.complete()
    assert retried == [tx] and assistant.state == "success"


def test_cleanup_failure_retries_cleanup_instead_of_installing(assistant):
    tx = transaction("cleanup_failed")
    assistant._mode = "install"
    assistant._show_error("cleanup interrupted", tx)
    assistant.retry()
    assert assistant.state == "cleaning" and not assistant.canCancel
    cleaned = []
    assistant.worker.engine.cleanup = cleaned.append
    assistant.worker.complete()
    assert cleaned == [tx] and assistant.state == "cancelled"


def test_close_during_installation_waits_for_cancellation(assistant):
    closed = []
    assistant.closeRequested.connect(lambda: closed.append(True))
    assistant.requestInstallation()
    worker = assistant.worker
    assistant.requestClose()
    assert worker.cancel_requested.is_set()
    assert closed == [] and not assistant.canCancel
    worker.engine.install = lambda *_: transaction()
    worker.complete()
    assert assistant.state == "cancelled" and closed == [True]


@pytest.mark.parametrize("mode", ["system", "distrobox", "reboot"])
def test_close_during_system_work_never_cancels_it(assistant, mode):
    closed = []
    assistant.closeRequested.connect(lambda: closed.append(True))
    assistant._run(lambda _: None, lambda _: assistant.closeRequested.emit(), mode)
    worker = assistant.worker
    assistant.requestClose()
    assert not worker.cancel_requested.is_set() and closed == []
    worker.complete()
    assert closed == [True]


def test_a_worker_ending_without_result_does_not_claim_success(assistant):
    assistant.requestInstallation()
    assistant.worker.finished.emit()
    assert assistant.state == "error"
    assert "without a result" in assistant.status


def test_failed_inspection_can_be_retried_without_a_transaction(qt_app, store, tmp_path):
    attempts = []

    def inspect(*_):
        attempts.append(True)
        raise ValueError("damaged package")

    controller = LiveInstaller(
        tmp_path / "bad.deb", store=store, worker_factory=ManualWorker, inspector=inspect
    )
    for _ in range(2):
        controller.inspect() if not attempts else controller.retry()
        controller.worker.complete()
        assert controller.state == "error" and controller.canRetry
    assert len(attempts) == 2


def test_live_installer_receives_a_real_threads_completion(qt_app, assistant):
    def factory(store, operation, parent):
        worker = Worker(store, operation, parent)
        worker.engine.install = lambda *_: transaction()
        return worker

    assistant.worker_factory = factory
    assistant.requestInstallation()
    worker = assistant.worker
    try:
        wait_until(lambda: assistant.worker is None)
        assert assistant.state == "success"
    finally:
        import shiboken6

        if shiboken6.isValid(worker) and worker.isRunning():
            worker.cancel_requested.set()
            assert worker.wait(5000)


@pytest.mark.parametrize("gate", ["checking", "required"])
def test_required_update_or_migration_blocks_installation(assistant, gate):
    assistant._legacy_migration = SimpleNamespace(
        checking=gate == "checking", required=gate == "required"
    )
    assistant.requestInstallation()
    assert assistant.worker is None
    assert assistant.state == "ready"


def test_application_update_gate_is_enforced_before_starting_a_worker(assistant):
    assistant._application_updates = SimpleNamespace(installAllowed=False)
    assistant.requestInstallation()
    assert assistant.worker is None and assistant.state == "ready"
    assistant._application_updates.installAllowed = True
    assistant.requestInstallation()
    assert assistant.state == "installing"
    assistant.worker.engine.install = lambda *_: transaction()
    assistant.worker.complete()
    assert assistant.state == "success"
