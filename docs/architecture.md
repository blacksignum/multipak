# Architecture

The Installation Wizard and Application Manager share a Python backend and
installation records. Their Kirigami interfaces send operations to a worker
thread and receive progress and results through Qt signals.

The native build uses system Python and Qt. The Flatpak provides its own runtime
and routes tools such as Distrobox and Podman through `flatpak-spawn`.

## Main components

Paths are relative to `src/multipak`.

| Area | Main modules |
| --- | --- |
| Interface and preferences | `kirigami/`, `localization.py`, `integration/file_associations.py` |
| Linux package inspection and installation | `metadata.py`, `packages/`, `engine.py`, `system/installer.py` |
| Distrobox container discovery and management | `containers/catalog.py`, `containers/environments.py`, `containers/manager.py`, `containers/dashboard.py` |
| Linux container and package updates | `updates.py`, `package_updates.py`, `package_check.py` |
| AppImages | `appimage/installer.py`, `appimage/container.py`, `appimage/updates.py` |
| Snaps | `snap/backend.py`, `snap/sandbox.py`, `snap/store.py`, `snap/daemons.py` |
| Android packages and Waydroid instances | `android/bundle.py`, `android/backend.py`, `android/instances.py` |
| Privileged host operations | `system/privileged.py`, `system/privileged_helper.py` |
| Process execution and progress | `worker.py`, `process.py`, `host.py`, `containers/progress.py` |
| Records and desktop integration | `store.py`, `integration/desktop.py`, `integration/guest.py` |

## Records and recovery

Each installation has its own manifest and log under
`$XDG_DATA_HOME/multipak/installations`. A process lock prevents concurrent
MultiPak changes. Retry checks the saved package hash and verifies the container
before resuming. Reuse also checks the distribution and version.

Container ownership is recorded separately, so it survives removal of the first
application. A container name alone does not prove ownership. Before deleting a
container, MultiPak checks its identity, ownership and remaining references.
It keeps the base image and home folder by default. Deleting the home requires
a separate confirmation and a verified, unshared path.

Cancellation preserves shared containers and dependencies. If a package operation
is still running in a shared container, MultiPak waits for it to finish before
removing the target package. Failed cleanup leaves a record for retry.

## Package operations

Distrobox installs packages and their dependencies inside the container. Arch
installations run a full package upgrade first to avoid a partial upgrade.
MultiPak exports application shortcuts to the desktop. AppImage shortcuts launch
the extracted entry point.

The Snap backend downloads or reads local snaps and runs applications through
bubblewrap. Background services use systemd user units.

The Android backend installs apps in managed Android 11 or 13 instances, or in
an existing system Waydroid environment selected in the wizard. The managed
instances use MultiPak's bundled Waydroid runtime with the host's Waydroid
installation and include the MultiPak Android Controller for file sharing and
keyboard gestures.

Podman and the package manager can report download progress during installation
and container updates. When no percentage is available, the interface shows
indeterminate activity. The installer reports success after verification.

Direct RPM installation is separate from container operations. The privileged
helper reads the staged file with the requesting user's permissions, rejects
symlinks and nonregular files, and verifies the hash of a private copy before
passing it to rpm-ostree.

Distrobox shares resources with the host and is not a security sandbox.
