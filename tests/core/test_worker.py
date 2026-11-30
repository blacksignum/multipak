# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Exercise the real QThread and its completion, failure and cancellation signals."""

import threading

import pytest
from PySide6.QtCore import QObject, QThread, Slot
from support.qt import wait_until

from multipak.process import Cancelled
from multipak.worker import Worker


class Results(QObject):
    def __init__(self):
        super().__init__()
        self.events = []
        self.threads = []

    @Slot(object)
    def success(self, result):
        self.events.append(("success", result))
        self.threads.append(QThread.currentThread())

    @Slot(str, object)
    def failure(self, message, tx):
        self.events.append(("failure", message, tx))

    @Slot()
    def abandoned(self):
        self.events.append(("abandoned",))


def run_worker(worker, results):
    worker.succeeded.connect(results.success)
    worker.failed.connect(results.failure)
    worker.abandoned.connect(results.abandoned)
    worker.start()
    try:
        wait_until(lambda: not worker.isRunning())
        wait_until(lambda: bool(results.events))
    finally:
        worker.cancel_requested.set()
        assert worker.wait(5000)


def test_success_is_delivered_on_the_gui_thread(qt_app, store):
    operation_threads, logs, progress = [], [], []

    def operation(engine):
        operation_threads.append(QThread.currentThread())
        engine._log("working")
        engine.progress(50, "halfway")
        return {"installed": True}

    worker, results = Worker(store, operation), Results()
    worker.log.connect(logs.append)
    worker.progress.connect(lambda *args: progress.append(args))
    run_worker(worker, results)
    assert results.events == [("success", {"installed": True})]
    assert operation_threads[0] != qt_app.thread()
    assert results.threads == [qt_app.thread()]
    assert logs == ["working"]
    assert progress == [(50, "halfway")]


@pytest.mark.parametrize("has_transaction", [False, True])
def test_failure_keeps_the_transaction_and_never_cleans_it_implicitly(
    qt_app, store, has_transaction
):
    tx = object() if has_transaction else None
    cleaned = []

    def operation(engine):
        engine.tx = tx
        engine.cleanup = cleaned.append
        raise RuntimeError("installation failed")

    worker, results = Worker(store, operation), Results()
    run_worker(worker, results)
    assert results.events == [("failure", "installation failed", tx)]
    assert cleaned == []


@pytest.mark.parametrize("has_transaction", [False, True])
@pytest.mark.parametrize("requested_after_operation", [False, True])
def test_cancellation_cleans_only_its_transaction(
    qt_app, store, has_transaction, requested_after_operation
):
    tx = object() if has_transaction else None
    cleaned = []

    def operation(engine):
        engine.tx = tx
        engine.cleanup = cleaned.append
        if requested_after_operation:
            engine.cancelled.set()
            return "must not become success"
        raise Cancelled

    worker, results = Worker(store, operation), Results()
    run_worker(worker, results)
    assert results.events == [("abandoned",)]
    assert cleaned == ([tx] if has_transaction else [])


def test_cleanup_failure_is_reported_instead_of_claiming_cancellation(qt_app, store):
    tx = object()

    def operation(engine):
        engine.tx = tx
        engine.cleanup = lambda _: (_ for _ in ()).throw(OSError("cleanup failed"))
        raise Cancelled

    worker, results = Worker(store, operation), Results()
    run_worker(worker, results)
    assert results.events == [("failure", "cleanup failed", tx)]


def test_cancellation_event_reaches_an_operation_already_running(qt_app, store):
    entered = threading.Event()

    def operation(engine):
        entered.set()
        assert worker.cancel_requested.wait(3)
        return "finished its current step"

    worker, results = Worker(store, operation), Results()
    worker.succeeded.connect(results.success)
    worker.failed.connect(results.failure)
    worker.abandoned.connect(results.abandoned)
    worker.start()
    try:
        assert entered.wait(3)
        worker.cancel_requested.set()
        wait_until(lambda: bool(results.events))
        assert results.events == [("abandoned",)]
    finally:
        worker.cancel_requested.set()
        assert worker.wait(5000)
