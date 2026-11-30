# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Container cards and confirmed Distrobox operations for the application manager."""

from PySide6.QtCore import Property, QObject, QProcess, Signal, Slot

from multipak import host
from multipak.containers import dashboard
from multipak.localization import tr
from multipak.worker import Worker

from .manager_icons import GENERIC_ICON, application_icon, application_name


class DistroboxContainers(QObject):
    changed = Signal()
    statsChanged = Signal()

    def __init__(self, store, parent=None, *, worker_factory=Worker, preview=False):
        super().__init__(parent)
        self.store, self.preview = store, preview
        self.worker_factory = worker_factory
        self.worker = self._stats_worker = None
        from multipak.models import ENVIRONMENTS

        self._profiles = ENVIRONMENTS
        self._rows, self._stats = [], {}
        self._status = self._logs = ""
        self._error = False
        self._mode = ""
        self._result = (False, "")

    @Property("QVariantList", notify=changed)
    def profiles(self):
        return [{"id": profile.id, "label": profile.title} for profile in self._profiles]

    @Slot()
    def loadProfiles(self):
        from multipak.containers.catalog import load_catalog

        self._run(
            lambda engine: load_catalog(engine.runner, self.store.root / "image-catalog.json"),
            "profiles",
        )

    @Slot(str, result=str)
    def nameError(self, name):
        from multipak.containers.environment_choices import custom_name_error

        return custom_name_error(name, (row["label"] for row in self._rows))

    @Slot(str, result=bool)
    def validName(self, name):
        return not self.nameError(name)

    @Slot(str, str)
    def create(self, profile_id, name):
        profile = next((item for item in self._profiles if item.id == profile_id), None)
        if profile is not None:
            self._run(lambda engine: dashboard.create(engine, profile, name), "create")

    @Property("QVariantList", notify=changed)
    def rows(self):
        transactions = {tx.id: tx for tx in self.store.transactions()}
        return [
            dict(
                row,
                apps=[
                    dict(
                        app,
                        name=application_name(self.store, transactions[app["id"]]),
                        icon=application_icon(self.store, transactions[app["id"]]),
                    )
                    if app["id"] in transactions
                    else dict(app, icon=GENERIC_ICON)
                    for app in row.get("apps", [])
                ],
            )
            for row in self._rows
        ]

    @Property(bool, notify=changed)
    def busy(self):
        return self.worker is not None

    @Property(str, notify=changed)
    def status(self):
        return self._status

    @Property(str, notify=changed)
    def logs(self):
        return self._logs

    @Property(bool, notify=changed)
    def hasError(self):
        return self._error

    @Property("QVariantMap", notify=statsChanged)
    def stats(self):
        return self._stats

    @Slot()
    def refresh(self):
        self._run(dashboard.discover, "refresh")

    @Slot(str, str, "QStringList", bool)
    def act(self, identifier, action, confirmed_apps, delete_home=False):
        row = next((row for row in self._rows if row["id"] == identifier), None)
        if row is None or action not in ("start", "stop", "restart", "update", "remove"):
            return
        # Reject a changed list instead of silently widening the confirmation.
        if sorted(confirmed_apps) != sorted(app["id"] for app in row["apps"]):
            self._status, self._error = (
                tr("The application list changed. Refresh and try again."),
                True,
            )
            self.changed.emit()
            return

        def operation(engine):
            if sorted(confirmed_apps) != sorted(
                tx.id for tx in dashboard.applications(engine.store, identifier)
            ):
                raise ValueError(tr("The application list changed. Refresh and try again."))
            if action == "remove":
                return dashboard.remove(
                    engine, identifier, delete_home, confirmed_apps, row["label"]
                )
            return dashboard.act(engine, identifier, action, confirmed_apps)

        self._run(operation, action)

    @Slot(str, str)
    def openApplication(self, identifier, transaction_id):
        if self.busy or self.preview:
            return
        transactions = dashboard.applications(self.store, identifier)
        tx = next(
            (tx for tx in transactions if tx.id == transaction_id and tx.status == "installed"),
            None,
        )
        if tx is None:
            return
        try:
            shortcut = next(
                (
                    self.store.launcher(tx, name)
                    for name in tx.launchers
                    if self.store.launcher(tx, name).is_file()
                ),
                None,
            )
            if shortcut is None:
                raise ValueError(tr("No application shortcut was found."))
            argv = host.command(["gio", "launch", str(shortcut)])
            result = QProcess.startDetached(argv[0], argv[1:])
            if not (result[0] if isinstance(result, tuple) else result):
                raise RuntimeError(tr("Could not open the application."))
        except (OSError, RuntimeError, ValueError) as error:
            self._status, self._error = str(error), True
            self.changed.emit()

    @Slot(str, str)
    def recreateShortcut(self, identifier, transaction_id):
        self._run(
            lambda engine: dashboard.recreate_shortcuts(engine, identifier, transaction_id),
            "shortcuts",
        )

    def _run(self, operation, mode):
        if self.busy:
            return
        if self.preview:
            self._status = tr("This is a preview. No container was changed.")
            self.changed.emit()
            return
        self.stopStats()
        self._mode, self._error, self._logs = mode, False, ""
        self._status = (
            tr("Loading Distrobox containers…")
            if mode == "refresh"
            else tr("Working on the container…")
        )
        self._result = (False, tr("The operation was not completed."))
        worker = self.worker_factory(self.store, operation, self)
        self.worker = worker
        worker.succeeded.connect(self._succeeded)
        worker.failed.connect(self._failed)
        worker.abandoned.connect(lambda: self._failed(tr("The operation was cancelled."), None))
        worker.progress.connect(self._progress)
        worker.log.connect(self._log)
        worker.finished.connect(self._finished)
        self.changed.emit()
        worker.start()

    def _succeeded(self, value):
        self._result = (True, value)

    def _failed(self, message, _tx):
        self._result = (False, message)

    def _progress(self, _value, text):
        self._status = text
        self.changed.emit()

    def _log(self, text):
        self._logs = (self._logs + text + "\n")[-200000:]
        self.changed.emit()

    def _finished(self):
        worker, self.worker = self.worker, None
        worker.deleteLater()
        ok, result = self._result
        self._error = not ok
        if ok and self._mode == "profiles":
            self._profiles = result
        elif ok:
            self._rows = result
            self._stats = {}
            self.statsChanged.emit()
        self._status = (
            ("" if self._mode in ("refresh", "profiles") else tr("Operation completed."))
            if ok
            else str(result)
        )
        self.changed.emit()

    @Slot()
    def refreshStats(self):
        if self.preview or self.busy or self._stats_worker is not None or not self._rows:
            return
        rows = [dict(row) for row in self._rows]
        worker = self.worker_factory(
            self.store, lambda engine: dashboard.sample(engine, rows), self
        )
        self._stats_worker = worker
        worker.succeeded.connect(self._stats_ready)
        worker.finished.connect(self._stats_finished)
        worker.start()

    def _stats_ready(self, result):
        self._stats = result
        self.statsChanged.emit()

    def _stats_finished(self):
        if self._stats_worker is not None:
            self._stats_worker.deleteLater()
            self._stats_worker = None

    @Slot()
    def stopStats(self):
        worker, self._stats_worker = self._stats_worker, None
        if worker is not None:
            worker.cancel_requested.set()
            worker.wait()
            worker.deleteLater()
