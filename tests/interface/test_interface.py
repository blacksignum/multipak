# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""The real windows, with sample data: the side bar, the lists' buttons and the wizard.

These tests click on the QML interface as a person would, so a button that disappears
or calls the wrong thing after a change to the layout is noticed. Nothing is installed.
"""

import os

import pytest

pytest.importorskip("PySide6.QtQuick")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
os.environ["MULTIPAK_LANGUAGE"] = "en"

from PySide6.QtCore import QObject, QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from multipak.kirigami.main import create_preview  # noqa: E402
from multipak.kirigami.manager import create_preview_manager  # noqa: E402
from multipak.kirigami.shutdown import release_engine  # noqa: E402


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    # Kirigami comes from the desktop (or the Flatpak runtime), not from pip.
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(b"import org.kde.kirigami\nimport QtQuick\nItem {}", "")
    if component.isError():
        pytest.skip("Kirigami is not installed")
    return app


def wait(predicate, timeout=5000):
    for _ in range(timeout // 20):
        if predicate():
            return True
        QTest.qWait(20)
    return predicate()


def find(window, name):
    """The item called name in the window, preferring the one on screen, or None."""
    items = list(window.findChildren(QObject, name))
    pending = [window.contentItem()]
    while pending:
        current = pending.pop()
        if current.objectName() == name and current not in items:
            items.append(current)
        pending.extend(current.childItems())
    visible = [item for item in items if item.property("visible")]
    return (visible or items or [None])[0]


def shown(window, name):
    item = find(window, name)
    return item is not None and item.property("visible") and item.width() > 0


def appears(window, name):
    return wait(lambda: shown(window, name))


def ready(window, name):
    """Shown and enabled: the windows start disabled until their startup checks end."""
    return shown(window, name) and find(window, name).property("enabled")


def click(window, name):
    def position():
        item = find(window, name)
        if item is None or not item.property("visible") or not item.property("enabled"):
            return None
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        if 0 <= point.x() < window.width() and 0 <= point.y() < window.height():
            return point
        return None

    # A new page may be visible before the fitted window and footer finish layout.
    assert wait(lambda: position() is not None), name
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, position())
    QTest.qWait(150)


@pytest.fixture
def manager(application):
    engine, controller, window = create_preview_manager(application)
    window.show()
    assert wait(lambda: ready(window, "managerNav_install"))
    yield controller, window
    release_engine(application, engine, window)


def test_the_side_bar_opens_each_section(manager):
    controller, window = manager
    for key in ("install", "remove", "update", "snaps", "associations", "language"):
        click(window, "managerNav_" + key)
        assert wait(lambda: not controller.busy)
        assert find(window, "managerNav_" + key).property("highlighted"), key
        assert controller.mode == {"snaps": "services", "language": "languages"}.get(key, key)
    assert appears(window, "managerNav_waydroid")


def test_about_is_the_last_item_and_opens_its_window(manager):
    _controller, window = manager
    about = find(window, "managerNav_about")
    language = find(window, "managerNav_language")
    assert about.mapToScene(QPointF(0, 0)).y() > language.mapToScene(QPointF(0, 0)).y()
    click(window, "managerNav_about")
    dialog = window.findChild(QObject, "managerAboutDialog")
    assert wait(lambda: dialog.property("visible"))
    # About is a window, not a section: the side bar keeps its place.
    assert not about.property("highlighted")
    dialog.close()


def test_each_application_has_its_own_buttons_and_the_footer_only_closes(manager):
    controller, window = manager
    click(window, "managerNav_remove")
    assert wait(lambda: not controller.busy and controller.rows)
    assert appears(window, "managerRowRemoveButton0")
    assert appears(window, "managerRefreshButton")
    assert appears(window, "managerCloseButton")
    # The old footer buttons are gone.
    assert find(window, "managerActionButton") is None
    asked = []
    controller.confirmationRequested.connect(lambda: asked.append(True))
    click(window, "managerRowRemoveButton0")
    assert asked == [True]
    # The confirmation opens; closing it uninstalls nothing.
    dialog = window.findChild(QObject, "removalDialog")
    assert wait(lambda: dialog.property("visible"))
    dialog.close()
    controller.cancelRemoval()
    assert wait(lambda: not dialog.property("visible"))

    click(window, "managerNav_update")
    assert wait(lambda: not controller.busy and controller.rows)
    assert appears(window, "managerCheckUpdatesButton")
    assert appears(window, "managerUpdateAllButton")
    updatable = [i for i, row in enumerate(controller.rows) if row.get("updatable")]
    assert updatable
    assert appears(window, f"managerRowUpdateButton{updatable[0]}")


def test_the_install_page_welcomes_and_offers_both_tools(manager):
    controller, window = manager
    click(window, "managerNav_install")
    assert controller.mode == "install"
    assert appears(window, "managerChooseFileButton")
    assert appears(window, "snapNameField")
    assert appears(window, "snapStoreSiteLink")
    assert not find(window, "confirmSnapStoreButton").property("enabled")


def test_saving_a_language_retranslates_the_open_window(application, tmp_path):
    from multipak.kirigami.languages import Languages
    from multipak.localization import LanguageSettings

    service = Languages(application, LanguageSettings(tmp_path / "config"))
    application._multipak_languages = service
    service.choose(2)  # English
    service.save(False)
    engine, controller, window = create_preview_manager(application)
    window.show()
    try:
        assert wait(lambda: ready(window, "managerNav_language"))
        click(window, "managerNav_language")
        assert appears(window, "languageHeading")
        assert find(window, "languageHeading").property("text") == "Language"
        service.choose(1)  # Português (Brasil)
        click(window, "languageSaveButton")
        assert wait(lambda: find(window, "languageHeading").property("text") == "Idioma")
    finally:
        service.choose(2)
        service.save(False)
        del application._multipak_languages
        release_engine(application, engine, window)


def test_the_wizard_moves_from_the_welcome_to_the_method(application):
    engine, _bridge, window = create_preview(application)
    window.show()
    try:
        assert wait(lambda: ready(window, "continueButton"))
        assert appears(window, "searchButton")
        click(window, "continueButton")
        assert wait(lambda: window.property("currentPage").objectName() == "methodPage")
        assert appears(window, "methodContinueButton")
    finally:
        release_engine(application, engine, window)


@pytest.mark.parametrize("outcome", ["success", "retry", "cancel"])
def test_installer_buttons_complete_retry_or_cancel_a_transaction(
    application, store, tmp_path, monkeypatch, outcome
):
    from support.qt import ManualWorker

    from multipak.kirigami import main as installer
    from multipak.kirigami.live import LiveInstaller
    from multipak.models import ENVIRONMENTS, Package, PackageInspection, Transaction

    bind_migration = installer.bind_legacy_migration
    monkeypatch.setattr(
        installer,
        "bind_legacy_migration",
        lambda engine, bridge, **kwargs: bind_migration(engine, bridge, preview=True),
    )
    package = Package(tmp_path / "demo.deb", "deb", "Demo", "1", "all")
    profile = next(item for item in ENVIRONMENTS if item.id == "debian-stable")
    controller = LiveInstaller(
        package.path,
        store=store,
        worker_factory=ManualWorker,
        inspector=lambda *_: PackageInspection(package, environments=(profile,)),
    )
    controller.inspect()
    engine, _, window = installer.create_window(application, controller)
    window.show()
    controller.worker.complete()
    tx = Transaction(
        "f" * 32, "MultiPak-Debian-13", "image", "Demo", "1", "deb", "hash", status="installed"
    )
    try:
        assert wait(lambda: ready(window, "continueButton"))
        click(window, "continueButton")
        assert appears(window, "methodContinueButton")
        click(window, "methodContinueButton")
        assert appears(window, "environmentInstallButton")
        click(window, "environmentInstallButton")
        assert controller.state == "installing"
        assert appears(window, "installationProgress")
        worker = controller.worker
        if outcome == "retry":

            def fail(*_):
                worker.engine.tx = tx
                raise RuntimeError("download interrupted")

            worker.engine.install = fail
            worker.complete()
            assert appears(window, "operationRetryButton")
            assert find(window, "operationStatus").property("text") == "download interrupted"
            click(window, "operationRetryButton")
            controller.worker.engine.retry = lambda value: tx
        else:
            worker.engine.install = lambda *_: tx
            if outcome == "cancel":
                click(window, "operationCancelButton")
                assert worker.cancel_requested.is_set()
        controller.worker.complete()
        assert wait(lambda: controller.state == ("cancelled" if outcome == "cancel" else "success"))
        assert appears(window, "completionFinishButton")
        assert controller.worker is None
        click(window, "completionFinishButton")
        assert wait(lambda: not window.isVisible())
    finally:
        release_engine(application, engine, window)


def test_the_android_summary_draws_the_package_icon(application):
    import base64
    from pathlib import Path

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QImage
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    image = QImage(4, 4, QImage.Format_ARGB32)
    image.fill(0xFF3366FF)
    path = Path(os.environ.get("TMPDIR", "/tmp")) / "multipak-branch-icon.png"
    image.save(str(path))
    data = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
    path.unlink()
    import multipak.kirigami as kirigami

    engine = QQmlEngine()
    component = QQmlComponent(engine)
    branch = Path(kirigami.__file__).with_name("InstallationBranch.qml")
    component.setData(
        b'import QtQuick\nimport "."\nInstallationBranch { iconSource: "' + data.encode() + b'" }',
        QUrl.fromLocalFile(str(branch.with_name("BranchIconCheck.qml"))),
    )
    item = component.create()
    assert item is not None, component.errors()
    icon = next(
        child for child in item.findChildren(QObject) if child.property("requested") is not None
    )
    # Loaded from the package's data, without falling back to the generic icon.
    assert wait(lambda: icon.property("progress") == 1.0)
    assert not icon.property("failed")
    assert icon.property("source").toString().startswith("data:image/png")
