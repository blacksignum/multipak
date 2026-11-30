# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Load, save and reopen Android app preferences through the window controller."""

import pytest
from support.qt import ManualWorker

from multipak.kirigami import android_settings as module


@pytest.fixture
def settings(qt_app, store, monkeypatch):
    result = {"label": "Games", "touch": False, "arrows": True}
    monkeypatch.setattr(module.settings, "configure", lambda *_args, **_kwargs: dict(result))
    return module.AndroidSettings(
        store, "androida", "org.example.game", worker_factory=ManualWorker
    )


def test_preferences_cannot_be_saved_or_reopened_before_loading(settings):
    settings.save(True, True)
    settings.reopen()
    assert settings.worker is None and not settings.ready


def test_load_and_save_preserve_the_confirmed_values(settings, monkeypatch):
    settings.refresh()
    assert settings.busy
    settings.worker.complete()
    assert settings.ready and settings.containerName == "Games" and settings.arrows
    calls = []

    def configure(runner, identifier, package, **values):
        calls.append((identifier, package, values))
        return {
            "label": "Games",
            "touch": True,
            "arrows": False,
            "touch_changed": True,
        }

    monkeypatch.setattr(module.settings, "configure", configure)
    settings.save(True, False)
    worker = settings.worker
    settings.save(False, True)
    assert settings.worker is worker
    worker.complete()
    assert calls == [("androida", "org.example.game", {"touch": True, "arrows": False})]
    assert settings.touch and not settings.arrows and not settings.busy
    assert "Restart" in settings.status


def test_failed_save_does_not_claim_that_the_preferences_changed(settings, monkeypatch):
    settings.refresh()
    settings.worker.complete()

    def fail(*args, **kwargs):
        raise RuntimeError("Android disconnected")

    monkeypatch.setattr(module.settings, "configure", fail)
    settings.save(True, False)
    settings.worker.complete()
    assert settings.hasError and "Android disconnected" in settings.status
    assert not settings.touch and settings.arrows


def test_reopen_targets_only_the_selected_package(settings, monkeypatch):
    settings.refresh()
    settings.worker.complete()
    calls = []

    def reopen(runner, identifier, package, progress):
        calls.append((identifier, package))
        progress(-1, "Opening app")
        return {"label": "Games", "touch": False, "arrows": True}

    monkeypatch.setattr(module.settings, "reopen", reopen)
    settings.reopen()
    settings.worker.complete()
    assert calls == [("androida", "org.example.game")]
    assert not settings.hasError and "restarted" in settings.status
