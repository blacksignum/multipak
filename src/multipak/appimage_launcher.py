# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Keep shortcuts from earlier native installations working."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from multipak.appimage.launcher import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
