# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Input configuration for owned Android instances; never routes to personal Waydroid."""

import json

from multipak.android.backend import valid_package_id
from multipak.android.instances import InstanceWaydroid, discover, ensure_runtime, valid_id
from multipak.localization import tr


def owned(runner, identifier, package):
    if not valid_id(identifier) or not valid_package_id(package):
        raise ValueError(tr("Select an application from a MultiPak Android container."))
    entry = next((item for item in discover(runner) if item["id"] == identifier), None)
    if entry is None:
        raise ValueError(tr("Select an application from a MultiPak Android container."))
    return entry


def configure(
    runner,
    identifier,
    package,
    *,
    touch=None,
    arrows=None,
):
    entry = owned(runner, identifier, package)
    ensure_runtime(runner)
    arguments = ["app-config", "get", package]
    if touch is not None:
        arguments = ["app-config", "set", package, "--touch", "on" if touch else "off"]
        if arrows is not None:
            arguments.extend(["--arrows", "on" if arrows else "off"])
    output = InstanceWaydroid(runner, identifier).command(*arguments, timeout=90 if arrows else 20)
    try:
        result = json.loads(output)
        if not isinstance(result, dict) or any(
            type(result.get(key)) is not bool for key in ("touch", "arrows")
        ):
            raise ValueError
    except (ValueError, TypeError) as error:
        raise RuntimeError(tr("Android did not confirm the input preferences.")) from error
    return {**result, "label": entry["label"]}


def reopen(runner, identifier, package, progress):
    result = configure(runner, identifier, package)
    android = InstanceWaydroid(runner, identifier)
    progress(-1, tr("Restarting the application…"))
    android.command("prop", "set", "waydroid.active_apps", package)
    from multipak.system.privileged import call

    output = call(runner, "android", "reopen-app", identifier, package, timeout=150)
    if "MULTIPAK_ANDROID_APP_REOPENED" not in output.splitlines():
        raise RuntimeError(tr("Android did not confirm that the application was restarted."))
    return result
