# Scripts

Development, build, translation and Flatpak release scripts. Run commands from the
project root. See [local development](../docs/development.md) for setup.

## Overview

| Script | Purpose |
| --- | --- |
| [`install_local.py`](install_local.py) | Install MultiPak locally into a user virtual environment |
| [`register_desktop.py`](register_desktop.py) | Register `.desktop` launchers, icons, and MIME XMLs (called by `install_local.py`) |
| [`translations.py`](translations.py) | Extract source messages, validate `.po` catalogs, and compile `.mo` files |
| [`build_android_controller.py`](build_android_controller.py) | Build and sign `multipak-controller.apk` from `android/controller/` |
| [`build_waydroid_runtime.py`](build_waydroid_runtime.py) | Package `third_party/waydroid/` into `waydroid-runtime.tar.gz` |
| [`build_privileged_helpers.py`](build_privileged_helpers.py) | Bundle privileged helpers and `waydroid-runtime.tar.gz` into `privileged.tar.gz` |
| [`build_flatpak.py`](build_flatpak.py) | Build the Flatpak repository, installable bundle, and GPL sources bundle |
| [`create_flatpak_key.py`](create_flatpak_key.py) | Generate a passphrase-less GPG signing key for batch/CI Flatpak releases |
| [`publish_flatpak.py`](publish_flatpak.py) | Stage a signed Flatpak repository and update policy for GitHub Pages |

## Local installation

```bash
python3 scripts/install_local.py
```

Run without `sudo`. Creates or updates a virtual environment with
`--system-site-packages` at `$XDG_DATA_HOME/multipak-runtime` (default
`~/.local/share/multipak-runtime`), links commands into `~/.local/bin`, and registers
launchers, icons and MIME definitions.

## Translations

```bash
python3 scripts/translations.py --check     # Validate catalogs without modifying files
python3 scripts/translations.py             # Prune unused entries and compile .mo files
python3 scripts/translations.py --template  # Also regenerate locales/multipak.pot
```

`--check` fails on missing, unused, or empty translations and mismatched placeholders, and
cannot be combined with `--template`.

## Android runtime and privileged helpers

Rebuild these artifacts in order whenever their upstream inputs change:

1. **Android Controller APK** (when `android/controller/` changes):

   ```bash
   MULTIPAK_KEYSTORE_PASSWORD=... python3 scripts/build_android_controller.py \
     --java-home /path/to/jdk17 \
     --build-tools /path/to/android-sdk/build-tools/33+ \
     --android-jar /path/to/android-sdk/platforms/android-33+/android.jar \
     --keystore /path/to/release.keystore
   ```

   Writes `third_party/waydroid/assets/multipak-controller.apk`. Keep the keystore
   outside the repository and reuse the same signing key for upgrades.
   For development, use a disposable key with `--output /tmp/controller.apk`.
   See [APK verification](../checks/release/README.md#android-controller).

2. **Waydroid runtime archive** (when `third_party/waydroid/` or the APK changes):

   ```bash
   python3 scripts/build_waydroid_runtime.py
   ```

   Writes `src/multipak/assets/waydroid-runtime.tar.gz` and updates `RUNTIME_SHA256`
   in `src/multipak/android/instances_helper.py`.

3. **Privileged helper bundle** (when the runtime, a privileged helper, or the Polkit
   policy changes):

   ```bash
   python3 scripts/build_privileged_helpers.py
   ```

   Builds `src/multipak/assets/privileged.tar.gz`, writes
   `src/multipak/assets/privileged.sha256`, and updates `BUNDLE_SHA256` in
   `src/multipak/system/bootstrap_helpers.py`.

## Flatpak build and publication

Build a local unsigned bundle from the working tree:

```bash
python3 scripts/build_flatpak.py --local-source
```

Outputs go to `dist/flatpak/`: `multipak-<version>-<arch>.flatpak`,
`multipak-<version>-sources.flatpak` and `.sha256` checksums. With `--local-source`,
the Sources bundle is checked against an archive of the current source.

For signed builds, pass `--gpg-key`, `--repo-url` and
`--migration-bundle /path/to/multipak-1.0.3-x86_64.flatpak`. The migration bundle must
match the official 1.0.3 checksum. Use `--gpg-homedir` to select a signing directory
and `--expected-tag` to check the tag against the source version.

To create a batch/CI GPG signing key outside the source directory (default
`~/.config/multipak-release-signing`):

```bash
python3 scripts/create_flatpak_key.py
```

Stage the signed repository, Flatpak descriptors and update policy for GitHub Pages
without uploading. Requires Flatpak, OSTree and GnuPG:

```bash
python3 scripts/publish_flatpak.py \
  --repository dist/flatpak/repo \
  --output dist/pages \
  --legacy-output dist/legacy-pages \
  --repo-url https://example.org/repo/ \
  --public-key dist/flatpak/multipak.gpg \
  --version 1.1.0 \
  --gpg-key <FULL_GPG_FINGERPRINT>
```

Staging verifies repository integrity and signatures before writing final outputs.
Failures can be retried; existing outputs are preserved.

`--legacy-output` prepares a one-time deployment for the personal Pages site.
Publish its contents there to preserve the old update policy and redirect the old
Flatpak remote to `--repo-url`. Later releases use the organization's fixed URL.

See [tests](../tests/README.md) for the automated suite and
[release checks](../checks/release/README.md) for Flatpak, APK, migration and CI validation.
