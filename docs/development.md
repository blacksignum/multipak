# Local development

## Run locally

Use Linux with Python 3.11+ and matching system versions of Qt, PySide6, Kirigami
and Kirigami Addons. Container installs require Distrobox 1.8+ and rootless
Podman. Native RPM inspection requires `rpm`; AppImage extraction requires
`unsquashfs` for type 2 or `7zz`, `7z` or `bsdtar` for type 1.

From the project directory, run without sudo:

```bash
python3 scripts/install_local.py
```

Open MultiPak Application Manager from the application launcher or open a
supported package file to start the wizard.

## Development checks

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python scripts/translations.py --template
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest
.venv/bin/python -m build
```

Tests are grouped by subject under `tests/`: `snap/`, `android/`, `appimage/`,
`packages/` (with a folder per Linux package format), `containers/`, `interface/`,
`installation/`, `updates/`, `security/`, `integration/`, `system/`, `packaging/` and
`core/`. Shared fixtures remain in `tests/conftest.py`, and reusable builders live
in `tests/support/`.

Run one group with, for example, `python -m pytest tests/snap`. Add `-rs` to show
why tests were skipped.

For the required desktop profile, use matching distribution packages rather than
mixing pip's Qt with system Kirigami. For example, on Fedora:

```bash
sudo dnf install python3-pytest python3-pyside6 python3-pyyaml kf6-kirigami kf6-kirigami-addons kf6-qqc2-desktop-style squashfs-tools dash bubblewrap gnupg2
python3 checks/run_tests.py --desktop --strict-skips
```

The required profile fails on skipped cases. The `desktop` CI job runs it with
Fedora's matching Qt/KDE packages. The manually dispatched `flatpak-smoke` job
builds the Git ref selected for the workflow and checks the installed Flatpak in
a disposable runner.
See [the test map](../tests/README.md) and
[the packaged-release checks](../checks/release/README.md) for the boundaries of
these checks and the desktop scenarios that require a disposable VM.

## Interface

QML files and Python controllers live in `src/multipak/kirigami/`.
`Welcome.qml` opens the wizard and `Manager.qml` opens the application manager, whose
header and side bar are in `ManagerShell.qml` and whose tools are in `ManagerPage.qml`,
`AssociationPage.qml` and `LanguagePage.qml`.
Both share `AboutWindow.qml`.

`tests/interface/test_interface.py` opens the real windows with sample data and clicks through
them, so it runs with the other tests. To look at a screen, open a preview:
`python3 src/multipak/kirigami/bootstrap.py --manager --preview --page update` (or
without `--manager` for the wizard); `--screenshot FILE` saves it as an image.
The Waydroid integration has its own scripts in
[checks/native_ui](../checks/native_ui/README.md).

## Icons

The icons live in `src/multipak/kirigami/assets`: `multipak.svg` (the application),
`multipak-installer.svg` and `multipak-manager.svg`. The installer and manager also have
a PNG copy for launchers and icon caches; when one of these icons changes, edit the SVG
and export the PNG again.

The launchers in `data` use the IDs `io.github.multipak.installer` and
`io.github.multipak.manager`. The Flatpak exports one desktop entry,
`io.github.blacksignum.multipak.desktop`, for the manager and file activation.

## Translations

Write source messages in English. Use `tr()` in Python, `mark()` for constants
translated later, and `qsTr()` in QML. Keep numbered placeholders intact.

Catalogs are stored in `src/multipak/locales/<locale>/LC_MESSAGES/multipak.po`.
After changing source messages, run the command below to refresh the template,
update the catalogs, then run it again to validate and compile the translations.

```bash
python3 scripts/translations.py --template
```

## Build the Android runtime and privileged helpers

If you modify `android/controller/`, `third_party/waydroid/`, or any privileged
helper in `src/multipak/`, rebuild these artifacts in order:

1. **Android Controller APK** (when `android/controller/` changes):
   ```bash
   MULTIPAK_KEYSTORE_PASSWORD=... python3 scripts/build_android_controller.py \
     --java-home ... --build-tools ... --android-jar ... --keystore ...
   ```
   This updates `third_party/waydroid/assets/multipak-controller.apk` (keep the signing
   keystore outside the repository and reuse the same key for upgrades).
2. **Waydroid runtime archive** (when `third_party/waydroid/` or the APK changes):
   ```bash
   python3 scripts/build_waydroid_runtime.py
   ```
   This builds `src/multipak/assets/waydroid-runtime.tar.gz` (each entry must stay
   within 2 MiB and the compressed archive within 8 MiB) and updates `RUNTIME_SHA256`
   in `src/multipak/android/instances_helper.py`.
3. **Privileged helper bundle** (when the runtime or any privileged helper changes):
   ```bash
   python3 scripts/build_privileged_helpers.py
   ```
   This builds `src/multipak/assets/privileged.tar.gz` and updates
   `src/multipak/assets/privileged.sha256` and `BUNDLE_SHA256` in
   `src/multipak/system/bootstrap_helpers.py`.

The Flatpak build packages the Waydroid runtime from `third_party/waydroid/`,
using the signed `multipak-controller.apk` already in that tree. It then rebuilds
the privileged helpers and runs `scripts/translations.py --template`.

## Build the Flatpak

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.flatpak.Builder org.kde.Sdk//6.11 io.qt.PySide.BaseApp//6.11
python3 scripts/build_flatpak.py --local-source
```

The build also creates `multipak-1.1.0-sources.flatpak` with the MultiPak source used
for the build, including the modified Waydroid tree, and the source archives of the
Flatpak dependencies (RPM, Lua, popt, squashfs-tools and python-zstandard).
Publish the Sources bundle next to the application bundle.

To install and open the test build on x86-64:

```bash
flatpak install --user dist/flatpak/multipak-1.1.0-x86_64.flatpak
flatpak run io.github.blacksignum.multipak
```

## Remove the privileged helper bundle

The privileged helper bundle stays on the host after you uninstall MultiPak.
Direct RPM installation and MultiPak's Android containers both use it. If you
plan to remove your Android containers too, remove them from the Application
Manager before uninstalling MultiPak. After uninstalling, these commands remove
the shared helper bundle and its authorization policy:

```bash
sudo rm -rf -- /usr/local/libexec/multipak-system
sudo rm -f -- /usr/share/polkit-1/actions/io.github.multipak.system-install.policy
```

RPMs installed on the system remain installed. If you kept any Android
containers, their privileged management operations require the bundle to be
installed again.

## Release checks

Run the automated checks and test the built Flatpak on a real desktop:

- Check first launch, file associations, language selection and store search.
- Install and remove each supported package format. Test RPM inspection on a
  host without `rpm`.
- Check uncached image downloads, container updates, cancellation and cleanup.
- Test sharing from the Android file manager to Linux on the first session of
  fresh Android 11 and 13 containers. See the
  [packaged-release checks](../checks/release/README.md) for the other Android scenarios.
- In a disposable VM, verify missing Distrobox and direct RPM installation on
  rpm-ostree systems.
- Verify signed updates and the upgrade from MultiPak 1.0.3.
