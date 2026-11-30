# Tests

This directory contains the automated tests for MultiPak. Many use temporary files
and simulated services; others run real processes or Qt windows. See
[local development](../docs/development.md#development-checks) for setup.

## Run tests

From the project root:

```bash
python3 checks/run_tests.py                         # Full suite
python3 checks/run_tests.py --desktop --strict-skips  # Interface, without skips
python3 -m pytest tests/snap -rs                     # One group, with skip reasons
python3 -m pytest tests --collect-only -q             # List test cases
python3 -m pytest tests/android -k translation -rs   # Select by name
```

`skipped` means a test did not run. The `--strict-skips` option fails if a selected
test is skipped. Some groups require system tools such as SquashFS, bubblewrap,
dash, or GnuPG. Interface tests need compatible PySide6, Qt, Kirigami, and KDE Qt
Quick modules; headless mode still requires these modules.

## Test groups

| Directory | Coverage |
| --- | --- |
| [android/](android/) | Android packages and Waydroid integration |
| [appimage/](appimage/) | AppImage installation, dependencies, and updates |
| [snap/](snap/) | Snap packages, services, and updates |
| [packages/](packages/) | Linux package formats, metadata, and suggestions |
| [containers/](containers/) | Container selection, progress, and removal |
| [installation/](installation/) | Installation and recovery |
| [interface/](interface/) | Qt/QML windows and controllers |
| [integration/](integration/) | Desktop integration, localization, and migration |
| [updates/](updates/) | Package, container, and MultiPak updates |
| [system/](system/) | Direct system installation and removal |
| [packaging/](packaging/) | Flatpak publication |
| [security/](security/) | Security boundaries and licenses |
| [core/](core/) | Host processes, workers, and storage |

Shared pytest fixtures are in [conftest.py](conftest.py); reusable test helpers are in
[support/](support/). Use `--collect-only` or search the test files to find individual
scenarios.

For Android instance checks and the installed Flatpak, see [checks/](../checks/README.md).
Simulated tests do not replace the real desktop scenarios in the release guide.
