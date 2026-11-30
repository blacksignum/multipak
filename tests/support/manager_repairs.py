# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import threading

from PySide6.QtCore import QObject, Signal

from multipak.engine import Engine


class InlineWorker(QObject):
    """Runs the operation at once, on the calling thread."""

    progress = Signal(int, str)
    log = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str, object)
    finished = Signal()

    def __init__(self, store, operation, parent=None):
        super().__init__(parent)
        self.engine = Engine(store, threading.Event())
        self.operation = operation

    def start(self):
        try:
            self.succeeded.emit(self.operation(self.engine))
        except Exception as error:
            self.failed.emit(str(error), None)
        self.finished.emit()
