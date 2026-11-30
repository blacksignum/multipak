# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Load MultiPak alongside the Qt bindings provided by its execution environment."""

import importlib.util
import sys
from pathlib import Path

package = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "multipak", package / "__init__.py", submodule_search_locations=[str(package)]
)
module = importlib.util.module_from_spec(spec)
sys.modules["multipak"] = module
spec.loader.exec_module(module)

from multipak.localization import tr  # noqa: E402

try:
    if "--android-settings" in sys.argv[1:]:
        sys.argv.remove("--android-settings")
        from multipak.kirigami.android_settings import main
    elif "--manager" in sys.argv[1:]:
        sys.argv.remove("--manager")
        from multipak.kirigami.manager import main
    else:
        from multipak.kirigami.main import main
except ImportError as error:
    raise SystemExit(tr("MultiPak could not load its interface: {0}").format(error)) from error

if "--preview" not in sys.argv[1:]:
    import logging

    from multipak.integration.desktop import migrate_shortcut_names
    from multipak.store import Store

    try:
        migrate_shortcut_names(Store())
        import threading

        from multipak.android.instances import sync_shortcuts
        from multipak.process import Runner

        sync_shortcuts(Runner(threading.Event(), logging.info))
    except (OSError, RuntimeError, ValueError):
        logging.getLogger(__name__).warning(
            "Could not synchronize desktop shortcuts", exc_info=True
        )

raise SystemExit(main())
