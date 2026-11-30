# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

from multipak.containers.distrobox_setup import DistroboxRequirement, WaydroidMissing


def test_the_manager_offers_waydroid_instead_of_an_error(qt_app, monkeypatch):
    from support.qt import ManualWorker

    from multipak.kirigami import android_environments as module

    purposes = []

    def create(*_args, **_kwargs):
        raise WaydroidMissing(
            "Install Waydroid on your system before preparing an Android environment."
        )

    def requirement(_engine, package, purpose):
        purposes.append((package, purpose))
        return DistroboxRequirement(True, False, purpose + " Install?", package=package)

    installs = []
    monkeypatch.setattr(module.environments, "create", create)
    monkeypatch.setattr(module, "host_requirement", requirement)
    monkeypatch.setattr(
        module, "install_host_package", lambda _e, package, _p: installs.append(package) or True
    )
    controller = module.AndroidEnvironments(None, worker_factory=ManualWorker)
    controller.create("android13", "Games")
    controller.worker.complete()
    assert purposes == [("waydroid", "MultiPak needs Waydroid to create Android containers.")]
    assert controller.waydroidSetup["canInstall"] and not controller.hasError
    assert "create Android containers" in controller.waydroidSetup["message"]
    controller.installWaydroid()
    controller.worker.complete()
    assert installs == ["waydroid"]
    assert controller.waydroidSetup["restartRequired"]
    assert not controller.waydroidSetup["canInstall"]
    controller.dismissWaydroidSetup()
    assert controller.waydroidSetup == {}
