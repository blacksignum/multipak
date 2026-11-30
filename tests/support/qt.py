# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Event-loop helpers and a worker whose completion is controlled by the test."""

import threading
import time
import weakref
from types import SimpleNamespace

from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest

from multipak.process import Cancelled


def wait_until(predicate, timeout=5000):
    deadline = time.monotonic() + timeout / 1000
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(5)
    assert predicate(), "The expected Qt state was not reached before the timeout"


class ManualWorker(QObject):
    progress = Signal(int, str)
    log = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str, object)
    abandoned = Signal()
    finished = Signal()

    def __init__(self, store, operation, parent=None):
        super().__init__(parent)
        self.cancel_requested = threading.Event()
        self.operation = operation
        reference = weakref.ref(self)
        self.engine = SimpleNamespace(
            store=store,
            runner=object(),
            tx=None,
            progress=lambda *args: reference().progress.emit(*args),
            log=lambda text: reference().log.emit(text),
        )
        self.started = False

    def start(self):
        self.started = True

    def complete(self):
        try:
            result = self.operation(self.engine)
            if self.cancel_requested.is_set():
                raise Cancelled
            self.succeeded.emit(result)
        except Cancelled:
            self.abandoned.emit()
        except Exception as error:
            self.failed.emit(str(error), self.engine.tx)
        self.finished.emit()

    def wait(self):
        return True

    def deleteLater(self):
        # The owning controller releases this synchronous test double. A fake
        # finished signal must not schedule native QThread-style destruction.
        self.deleted = True
