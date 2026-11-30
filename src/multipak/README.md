# Source map

This directory contains MultiPak's Python application and Qt Quick interface.
Use this map to find the relevant area; module docstrings describe individual
responsibilities. See [local development](../../docs/development.md) for setup
and [checks](../../checks/README.md) for validation commands.

## Directories

| Directory | Purpose |
| --- | --- |
| `kirigami/` | QML windows and Python controllers for the installer, application manager and Android settings. |
| `containers/` | Distrobox and Podman setup, environment selection and container lifecycle. |
| `packages/` | Additional Linux package handlers and distribution image support. |
| `appimage/` | AppImage inspection, installation, execution and updates. |
| `snap/` | Snap metadata, installation, sandboxing, execution and updates. |
| `android/` | APK handling, Android environments, runtime setup and integration with the Android controller. |
| `integration/` | Desktop shortcuts, file associations, icons and integration with the host desktop. |
| `system/` | Native system installation and privileged helpers for operations that require administrative access. |
| `locales/` | Translation catalogs. |
| `assets/` | MIME definitions and bundled runtime and privileged-helper archives. |

## Entry points

Native commands are declared in [pyproject.toml](../../pyproject.toml). The Flatpak
also provides `multipak-open`, which opens the manager or installer through the same
desktop identity so file portal permissions reach the correct application.

- `launcher.py` starts the installer, manager or Android settings through
  `kirigami/bootstrap.py`, which loads the interface with the appropriate Qt bindings.
- `android/launcher.py` starts a selected Android environment and opens its full interface.
- `appimage/launcher.py` and `snap/launcher.py` launch installed applications
  in those formats.
- `appimage_launcher.py` and `snap_launcher.py` preserve shortcuts created by
  earlier native installations. Keep these compatibility entry points when
  reorganizing code.

## Shared modules

| Module | Purpose |
| --- | --- |
| `engine.py` | Coordinates installation, removal and recovery operations. |
| `worker.py` | Runs operations outside the interface thread and reports progress. |
| `metadata.py`, `models.py` | Inspect package metadata and define shared data structures. |
| `store.py` | Persists managed application state and operation journals, with locking. |
| `storage.py` | Checks available disk space and reports storage errors. |
| `host.py`, `paths.py`, `process.py` | Handle the execution environment, application paths and subprocesses. |
| `updates.py`, `package_updates.py`, `update_notice.py` | Coordinate update checks and notices. |
| `package_check.py` | Checks package versions inside a container using its own Python. |
| `localization.py` | Resolves the selected language and translates application messages. |
| `__init__.py` | Declares the application version. |

## Main flow

A launcher opens the QML interface and its Python controllers. Operations run
through a worker and the engine, which delegate to the relevant package or runtime
components. The store records managed state, and desktop integration creates the
shortcuts and associations needed to launch installed applications.

Privileged operations use the helpers in `system/` and `android/`. Changes to
bundled helper or runtime sources may require rebuilding the corresponding
archives; see the [build scripts](../../scripts/README.md).
