# Android checks

These manual checks complement [the interface tests](../../tests/interface/test_interface.py).
Run from the project root with matching Python, PySide6, Qt Quick, Kirigami and
Kirigami Addons versions. For headless use, set `QT_QPA_PLATFORM=offscreen` and
`QT_QUICK_BACKEND=software`.

## Simulated interface

These checks preserve installed apps and containers. Screenshots overwrite same-named
files in `--output`. The scripts set English explicitly for interface text checks,
regardless of `MULTIPAK_LANGUAGE` or the desktop language.

~~~bash
python3 checks/native_ui/verify_about_android.py --output /tmp/multipak-checks/about
python3 checks/native_ui/verify_android_cards.py --output /tmp/multipak-checks/cards
python3 checks/native_ui/verify_android_settings.py --output /tmp/multipak-checks/settings
python3 checks/native_ui/verify_android.py --apk /path/to/test.apk --output /tmp/multipak-checks/android
python3 checks/native_ui/verify_android_modes.py --apk /path/to/test.apk --output /tmp/multipak-checks/modes
python3 checks/native_ui/verify_android_environments.py --apk /path/to/test.apk --output /tmp/multipak-checks/environments
~~~

Use a disposable, readable APK compatible with Android 11 and 13. Offscreen captures
cover window contents. Check title bars and window-manager behavior in a desktop session.

The runtime check uses temporary files and fake Android services. Use the system
Python with Waydroid's dependencies, including dbus-python, PyGObject and gbinder.

~~~bash
python3 checks/native_ui/verify_instance_runtime.py
~~~

## Real instances

Use a disposable system. These manually run checks install the bundled runtime and
create, start and modify Android containers outside pytest and CI. Reserve `mpwtesta`,
`mpwtestb` and `mpwtestc` for fixtures.

Preparation requires `/var/lib/waydroid/waydroid.cfg` and Android 13 system/vendor
images with the dates in `prepare_instance_fixtures.py`. It copies and hashes the images,
then enables test services. Run the sequence with a disposable APK absent from both
test instances.

~~~bash
pkexec python3 checks/native_ui/prepare_instance_fixtures.py
python3 checks/native_ui/verify_live_instances.py --apk /path/to/test.apk --output /tmp/multipak-checks/live
python3 checks/native_ui/verify_android_11.py --output /tmp/multipak-checks/android11
pkexec python3 checks/native_ui/cleanup_instance_fixtures.py
~~~

The Android 11 check downloads its instance if needed and tests it alongside Android 13.
Both instances must report at least one app. Local archives can also supply the
Android 11 fixture.

~~~bash
pkexec python3 checks/native_ui/prepare_android_11_fixture.py --reference /path/to/reference
~~~

The reference directory needs `android-system-channel.json`, `android-vendor-channel.json`
and `android11-images/` containing archives named in the Android 11 (18.1) channel records.
Their SHA-256 hashes are verified.

Cleanup removes fixture instances, data and shortcuts, keeping the installed runtime.
Failed operations require manual recovery.

See [the test runner](../run_tests.py) and [release checks](../release/README.md).
