# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""The update policy must actually control the UI and installation gate."""

from types import SimpleNamespace

import pytest
from support.qt import wait_until

from multipak import __version__
from multipak.kirigami import update_notice as module
from multipak.update_notice import Policy


@pytest.fixture
def state():
    return SimpleNamespace(
        checked_policy=lambda _: Policy("99.0.0", "0.0.0"),
        should_show=lambda *_: True,
        remember_later=lambda: None,
    )


def test_check_is_nonblocking_starts_once_and_offers_the_result(qt_app, state):
    calls, offered = [], []
    state.checked_policy = lambda key: calls.append(key) or Policy("99.0.0", "0.0.0")
    notice = module.UpdateNotice(enabled=True, state=state, key="test-key")
    notice.offered.connect(lambda: offered.append(True))
    assert notice.checking and not notice.installAllowed
    notice.start()
    notice.start()
    wait_until(lambda: not notice.checking)
    assert calls == ["test-key"] and offered == [True]
    assert notice.installAllowed and notice.latestVersion == "99.0.0"


def test_failed_check_releases_the_gate_without_a_spurious_notice(qt_app, state):
    def fail(_):
        raise OSError("offline")

    state.checked_policy = fail
    notice = module.UpdateNotice(enabled=True, state=state)
    offered = []
    notice.offered.connect(lambda: offered.append(True))
    notice.start()
    wait_until(lambda: not notice.checking)
    assert notice.installAllowed and not notice.required and offered == []


@pytest.mark.parametrize("minimum,required", [("0.0.0", False), ("99.0.0", True)])
def test_policy_blocks_only_unsafe_versions_and_cannot_be_snoozed(qt_app, state, minimum, required):
    remembered = []
    state.remember_later = lambda: remembered.append(True)
    notice = module.UpdateNotice(state=state)
    notice._received(Policy("99.0.0", minimum))
    assert notice.required is required
    assert notice.installAllowed is not required
    assert notice.remindLater() is not required
    assert remembered == ([] if required else [True])


def test_current_or_absent_policy_cannot_create_a_reminder(qt_app, state):
    notice = module.UpdateNotice(state=state)
    assert not notice.remindLater()
    notice._received(Policy(__version__, "0.0.0"))
    assert not notice.remindLater() and notice.installAllowed


def test_a_snoozed_optional_policy_does_not_offer_again(qt_app, state):
    state.should_show = lambda *_: False
    notice = module.UpdateNotice(state=state)
    offered = []
    notice.offered.connect(lambda: offered.append(True))
    notice._received(Policy("99.0.0", "0.0.0"))
    assert notice.installAllowed and offered == []


def test_reminder_write_failure_is_exposed_to_the_window(qt_app, state):
    def fail():
        raise OSError("read-only preferences")

    state.remember_later = fail
    notice = module.UpdateNotice(state=state)
    notice._received(Policy("99.0.0", "0.0.0"))
    changed = []
    notice.changed.connect(lambda: changed.append(True))
    assert notice.remindLater()
    assert "Could not save" in notice.error and changed == [True]


def test_store_failure_is_reported_and_uses_the_app_id(qt_app, state, monkeypatch):
    addresses = []
    monkeypatch.setattr(
        module.QDesktopServices, "openUrl", lambda url: addresses.append(url.toString()) or False
    )
    notice = module.UpdateNotice(state=state)
    notice.openStore()
    assert addresses == ["appstream://" + module.host.APP_ID]
    assert "Could not open" in notice.error


@pytest.mark.parametrize("checking,required", [(True, False), (False, True), (True, True)])
def test_migration_gate_takes_precedence_over_the_update_gate(checking, required):
    controller = SimpleNamespace(
        _legacy_migration=SimpleNamespace(checking=checking, required=required)
    )
    assert not module.installation_allowed(controller)


def test_finished_migration_defers_to_the_update_policy():
    controller = SimpleNamespace(
        _legacy_migration=SimpleNamespace(checking=False, required=False),
        _application_updates=SimpleNamespace(installAllowed=False),
    )
    assert not module.installation_allowed(controller)
    controller._application_updates.installAllowed = True
    assert module.installation_allowed(controller)
