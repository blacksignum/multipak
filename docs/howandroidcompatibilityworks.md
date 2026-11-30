# How MultiPak installs Android packages (APK, APKM, APKS and XAPK)

*MultiPak 1.1.0. Translated from the [Portuguese version](howandroidcompatibilityworks.pt-BR.md), which is the reference text.*

---

## 1. In plain terms

### 1.1 What is an APK?

APK is the package format for Android apps. An app can ship as a single APK or be split into
several: a base APK plus others with what varies from one device to another (processor, screen
size and language). Outside Google's store, split APKs usually come bundled in a single file.
MultiPak accepts these formats:

| Format | What it is |
| --- | --- |
| `.apk` | the app as a single APK |
| `.apkm` | split APKs in one file, from APKMirror |
| `.apks` | split APKs in one file, from bundletool (Google) and SAI |
| `.xapk` | split APKs in one file, from APKPure; may include extra app data (OBB files) |

MultiPak recognizes the format by its contents, not by its extension, so an Alpine Linux `.apk`
is never mistaken for an Android app.

### 1.2 What does MultiPak do?

1. **Reads the package** without installing or running anything: name, icon, version, the
   minimum Android version and the processors the app supports.
2. **Suggests the Android version:** the newest one it can set up (section 1.3).
3. **Installs it in an Android container** built with Waydroid (section 1.4). For a package
   with several parts, it picks only the ones that suit your computer.
4. **Sets up ARM translation** when the app needs it (section 1.5).
5. **Adds a menu shortcut** with the app's icon.

Android containers, what needs to be installed and the desktop integration are covered in the
[Waydroid integration guide](howwaydroidintegrationworks.md).

### 1.3 Which Android?

MultiPak creates containers with **Android 13** and **Android 11**, and suggests 13. The screen
explains the suggestion, with a confidence level:

- **High:** the app targets Android 13.
- **Medium:** the app states which Android it requires, but does not target 13.
- **Low:** the package does not state which Android it requires.

When the app requires an Android version the target does not have:

- **Newer than 13:** the app is refused as soon as the package is opened. The Wizard explains
  that MultiPak and Waydroid support up to Android 13, so the app cannot be installed.
- **12 or 13, with Android 11 chosen in the advanced settings** (a new container, an existing one
  or the system's Waydroid): a message right below the choice says the selected container uses
  Android 11 and asks for a newer version. **Continue** stays disabled until then.

### 1.4 The containers

- With **Default settings (recommended)**, the app goes into the `MultiPak-Android-13`
  container. If it does not exist yet, it is created on the spot (the first time, Android is
  downloaded and the system password may be requested).
- In the **Advanced settings**, you can use the default container, create one with another
  name or pick an existing MultiPak container. If the system's Waydroid is set up, the
  **Waydroid (existing environment)** option installs the app straight into it. In that case,
  the Android version already installed there applies.

Creating and managing containers is covered in the
[Waydroid integration guide](howwaydroidintegrationworks.md#13-the-multipak-containers-section).

### 1.5 ARM-only apps

Some apps are only built for ARM processors, like the ones made for phones. When you install one
of them, MultiPak lists the **ARM translation layer** under **Additional dependencies** and sets
it up once you confirm the installation. It is a Google component: it does not ship with
MultiPak and is only downloaded at that point. If the container already has a suitable layer, it
is reused. Installing the layer restarts Android.

It works on **Android 13** on **x86_64** computers with SSE4.2.

### 1.6 Uninstalling

- **Uninstall** removes the app from Android, its shortcut and MultiPak's record. The app's data,
  the container and the other apps are kept.
- If it was the container's last app, the Manager also offers to remove the container, with or
  without the saved data.

---

## 2. Technical details

Code paths are relative to `src/multipak`.

### 2.1 Module overview

| Module | Role |
| --- | --- |
| `metadata.py` | tells an Android APK (ZIP) apart from an Alpine APK (gzip TAR) |
| `android/apk.py` (`inspect_apk`) | reads the manifest's and resources' binary XML |
| `android/bundle.py` (`inspect_android`, `select_parts`, `select_variant`) | APKM, APKS and XAPK: parts, variants and OBB |
| `android/apks.py` | reads bundletool's `toc.pb` |
| `integration/suggestions.py` (`android_suggestion_details`, `android_too_new`, `android_version_mismatch`) | the Android suggestion, its confidence and the version messages |
| `kirigami/live.py` (`inspect_installation`) | reads the package in the Wizard and refuses it right away |
| `kirigami/main.py` (`androidSelectionValid`, `androidVersionProblem`), `kirigami/AndroidPage.qml`, `kirigami/AndroidAdvancedPage.qml` | container choice, version check and the message in the advanced settings |
| `android/backend.py` (`install`, `_finish`, `cleanup`) | installation, shortcuts and removal |
| `android/instances.py` (`create`, `discover_system`) | the default container and the existing Waydroid |
| `android/translation.py`, `android/translation_helper.py` | ARM translation |
| `android/expansions.py` | copying OBB files |
| `android/containers.py` | offering to remove an empty container |

### 2.2 Reading

- Nothing in the package is run. The manifest (`AndroidManifest.xml`) and resources are read
  straight from the binary XML, with limits (4 MB for the manifest, 32 MB for resources, up to
  100,000 entries).
- A ZIP with `AndroidManifest.xml` is an APK. With `toc.pb`, it is an APKS. Without either, the
  parts are read one by one: if there are OBB files or a `manifest.json`, it is an XAPK;
  otherwise, an APKM.
- Bundle limits: up to 512 parts, 2 GiB per part and 8 GiB in total.
- All parts must belong to the same app and version, with exactly one base part, no duplicate
  identifiers and no missing dependency. In an APKS, every variant must have the same identity.
- The name and icon from `info.json` and `icon.png` are only used when the base part has none.
  Identity, versions and compatibility always come from the APKs.
- OBB files must be named `main.<n>.<app>.obb` or `patch.<n>.<app>.obb` and sit in an expected
  path. Each one has its size and SHA-256 checked.
- Reading the parts follows App Manager's `ApkFile.java` (GPL-3.0+).
- Right after reading, `android_too_new` refuses the app if its minimum version is higher than
  the newest profile's (Android 13, SDK 33), and the Wizard shows the reason on the error screen.
  This also applies to the system's Waydroid, since no Waydroid image goes beyond Android 13.
- When choosing the container, `androidSelectionValid` only lets you continue if the app's
  minimum version fits the chosen Android: the profile's, for a MultiPak container, or the one in
  `build.prop`, for the system's Waydroid. When it does not fit, `androidVersionProblem` (through
  `android_version_mismatch`) provides the message shown in the advanced settings.

### 2.3 Choosing the parts

- **APKM and XAPK** (`select_parts`): keeps the base part, resources and languages, plus one
  architecture for the whole app (never mixing 32 and 64 bits) and, for each module, the screen
  density closest to Android's (`wm density`).
- **APKS** (`select_variant`): picks the highest-numbered complete variant that matches the
  container's SDK, architectures and density, without mixing APKs from different variants. If
  none fits, it tries again counting ARM architectures.
- Each chosen part is extracted under a name MultiPak generates, and its SHA-256 is checked again.

### 2.4 Installation

1. The package is copied into the transaction folder and read again. If the copy differs from
   what was reviewed, the installation stops. The copy's SHA-256 is stored, and **Try again**
   only continues if it has not changed.
2. The container is created if it does not exist yet, and Android is started.
3. If the app needs ARM and the translation was accepted in the review, it is installed
   (section 2.5). Then `compatible` checks the architectures.
4. If the app is already in Android and was not installed by this transaction, nothing changes.
5. A single APK goes through `waydroid app install`. A bundle goes through a single Android
   installer session (`pm install-create`, `install-write` and `install-commit`), with one
   authorization. Before that, if any chosen part requires a newer Android than the container's,
   the installation stops. If anything fails, the session is abandoned. The files go through an
   unprivileged staging folder, which also works in the Flatpak (`android/staging.py`).
6. OBB files are copied to `Android/obb/<app>/`.
7. The menu shortcut (`multipak-waydroid.<container>.<app>.desktop`) is created.

### 2.5 ARM translation

- The translation layer is Google's `libndk_translation`. MultiPak downloads a pinned archive (a
  revision of the `supremegamers/vendor_google_proprietary_ndk_translation-prebuilt`
  repository), up to 64 MB, and checks its SHA-256 before using it. No downloaded code is run.
- The folder layout and Android properties (`ro.dalvik.vm.native.bridge` and the architecture
  lists) follow the Waydroid Extras Script (`stuff/ndk.py`, GPL-3.0+).
- Only on Android 13 (SDK 33) on x86_64, with a processor that has SSE4.2. A property that
  advertises ARM does not count as translation on its own: `ro.dalvik.vm.native.bridge` must be
  set. If the container already has another translation layer, it is kept. Installing it
  restarts Android.
- During the review, `inspect_plan` neither starts nor initializes Android: while it is off, the
  screen only says that translation may be needed.

### 2.6 Removal

- `pm uninstall -k` removes the app and keeps its data. Android's package list is then queried
  again to confirm.
- If the container has no user apps left (MultiPak's helper app does not count) and no other
  record points to it, the Manager offers to remove it (`android/containers.py`).

### 2.7 The existing Waydroid

The system Waydroid's Android is only offered in the Advanced settings (`discover_system`), and
only once it has been initialized. MultiPak neither initializes it nor changes its settings. How
the system's Waydroid is checked before a container is set up is covered in the
[Waydroid integration guide](howwaydroidintegrationworks.md#22-the-runtime-and-the-systems-waydroid).
