# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Open one managed Android instance from the desktop launcher."""

import argparse
import logging
import sys
import threading
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from multipak.android.instances import InstanceWaydroid, valid_id  # noqa: E402
from multipak.appimage.launcher import notify  # noqa: E402
from multipak.localization import tr  # noqa: E402
from multipak.process import Runner  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    args = parser.parse_args()
    if not valid_id(args.instance):
        parser.error(tr("Invalid Android environment ID."))
    try:
        android = InstanceWaydroid(Runner(threading.Event(), logging.info), args.instance)
        android.ready()
        android.command("show-full-ui")
    except (OSError, RuntimeError, ValueError, TimeoutError) as error:
        notify(tr("Could not open Android."), str(error))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
