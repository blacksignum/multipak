# Release checks

Run from the project root in a disposable VM with a desktop session and the release bundle.

## Installed Flatpak

Install Flatpak and host `mksquashfs` (squashfs-tools) before running the check.

~~~bash
flatpak install --user dist/flatpak/multipak-1.1.0-x86_64.flatpak
python3 checks/release/verify_flatpak.py --expected-version 1.1.0 --output "$HOME/multipak-smoke"
~~~

Checks the version, app ID and file-handler identity, that the installer's own launcher is hidden
and opens no files, inspects a DEB, and uses two generated AppImages to test installation,
execution, update and removal with the packaged backend. Records and
shortcuts use temporary directories. Original fixtures and an unrelated sentinel must survive.

`--output` must be under your home. The check replaces `manager.png`, `installer.png`
and `flatpak-smoke.json`. A report is written only after every check passes. Captures of
the Manager and Installer previews must decode as nonempty images. Use the desktop
checks below to review their layout.

## File portal

In a desktop session with xdg-document-portal running, run:

~~~bash
python3 checks/release/verify_file_portal.py --output "$HOME/multipak-smoke/file-portal.json"
~~~

Requires host `mksquashfs` and `gdbus`. Uses temporary DEB and AppImage fixtures to verify
that the Flatpak cannot read documents granted only to the retired `.installer` identity,
and can inspect documents granted to its actual app ID. No application is installed or
executed. Temporary document grants are removed. A report is written only on success.

## Official version migration

Run migration with the matching KDE runtime already installed.

~~~bash
python3 checks/release/verify_flatpak_migration.py \
  --repository dist/pages/repo \
  --public-key dist/flatpak/multipak.gpg \
  --previous-bundle /path/to/multipak-1.0.2-x86_64.flatpak \
  --previous-bundle /path/to/multipak-1.0.3-x86_64.flatpak \
  --expected-version 1.1.0 \
  --output "$HOME/multipak-smoke/migration.json"
~~~

Verifies both baseline hashes and upgrades each bundle in a temporary HOME and Flatpak
installation with GPG enabled. It checks replacement of the old app ID and starts the new
app's Python to verify configuration and data preservation. The KDE runtime is reused
read-only. Failed runs remove the previous report.

## Android controller

~~~bash
python3 checks/release/verify_android_controller.py \
  --java-home /path/to/jdk \
  --build-tools /path/to/build-tools
~~~

Verifies the bundled APK's signature, package, version and source digest.
Use `--apk /path/to/test.apk` for a disposable build. CI compiles with a temporary
keystore and verifies both APKs. The official private key stays outside CI.

## Desktop checklist

Use disposable packages and a reference file to check data preservation.
Record the bundle version, distribution, desktop session and results.

1. Open a DEB and RPM from the file manager. Check suggestions, icons, paths and store search.
2. Install, open and remove a containerized app. Check the offer and confirmation for
   container removal, with its home preserved by default.
3. Cancel downloads and installations, then retry failures. Check cleanup and preservation
   of other apps and files.
4. Install and update a Snap with a service and an AppImage with missing dependencies.
   Check app closure, preserved data and the Manager's result.
5. Create two Android instances. Install an APK and an APK set, transfer files both ways
   and remove one instance. Check shortcuts, notifications, language, theme, audio and
   preservation of the other instance and personal Waydroid.
6. On rpm-ostree, check missing dependencies, denied/granted authorization and reboot
   behavior. Repeat for direct RPM installation.
7. Use a signed test repository to check updates, postponement, mandatory updates and
   migration. Use test signing keys.

See [Android checks](../native_ui/README.md) for instance preparation.

## CI

- `desktop` in `.github/workflows/check.yml` requires every selected desktop test to run.
- `flatpak-smoke` runs on `workflow_dispatch`, builds and installs the current source,
  then runs the smoke and migration checks.
- The release workflow runs regular CI, signed-bundle and migration checks before
  uploading assets and deploying Pages.
- Before signing, it stops unless the signing key is the one 1.0.x releases trust
  (`verify_release_key.py key`, compared with the key published on the personal site).
- After deploying Pages, `verify-site` checks that the new site serves the repository and
  update policy signed by that key (`verify_release_key.py site`). Replace the personal
  site's contents with `multipak-legacy-pages.tar.gz` only after this job passes: the
  personal site redirects previous releases to the new one.

Send local changes to GitHub and inspect the workflow results.
