# How MultiPak integrates Android apps

*MultiPak 1.1.0. Translated from the [Portuguese version](howwaydroidintegrationworks.pt-BR.md), which is the reference text.*

---

## 1. In plain terms

### 1.1 What does MultiPak add to Waydroid?

MultiPak ships a modified Waydroid (based on 1.6.3) that creates its own **Android containers**.
Each container is a separate Android, with its own images, apps, data, network and shortcuts. You
can have as many as you want, on Android 13 or 11: one for work and another for games, or one on
Android 11 for an app that does not work on 13. The system's Waydroid stays separate and is not
changed.

On top of Waydroid, MultiPak adds:

- the Manager's **MultiPak containers** section, to create, start, update and remove containers;
- shortcuts with the container's name, and notifications that point to the right container;
- the desktop's language, time zone and light or dark theme in Android (the theme changes at
  once, also with Android open);
- a preferences window for each app: mouse as touch and arrow keys as gestures;
- file transfers between Linux and Android.

### 1.2 What needs to be installed

- **The system's Waydroid.** MultiPak uses its parts (LXC, gbinder and the security rules). If
  Waydroid is missing, MultiPak offers to install it with `rpm-ostree`, and the computer must be
  restarted to finish. On a system without `rpm-ostree`, or with a Waydroid that is too old, it
  explains what is missing and shows **See how**, with the official installation guide.
- **A Wayland session.**

### 1.3 The MultiPak containers section

It is under **Application Manager → MultiPak containers**.

- In **Create custom container**, select **Android (Waydroid)**, the Android version and a name.
  The first preparation downloads the images and may ask for system authorization.
- Each container appears on a card, with its state, CPU and memory use and the **Open Android**
  button, which shows the full Android interface.
- Under **⋮ (More options)**, you can update or restart the container, start it at login, show the
  virtual keyboard, send files, show details and remove the container. When removing, the Android
  data is kept unless you check **Also delete this environment's Android data**.

### 1.4 Android apps on the desktop

- Each app has a menu shortcut with the app's name and the container's, and the panel shows the
  app's icon in the taskbar. Each container also has its own shortcut, which opens the whole
  Android. For example, in a container named "Work", the shortcuts are "Calculator (Work)" and
  "Waydroid (Work)".
- On Android 13 images, notifications appear on the desktop with the app's name and icon, linked
  to the right container's shortcut.
- When you open an app from its shortcut, the **Android application settings** window opens next
  to it, with **Use the mouse as touch input** and **Use arrow keys as swipe gestures**. The mouse
  change takes effect after the app restarts; the **Restart application…** button does that.
- **Show the virtual keyboard** (off by default) shows Android's on-screen keyboard, even with a
  physical keyboard. It applies to the whole container.
- **Start at login** (off by default) keeps Android ready from the moment you log in to the
  desktop, so apps open without waiting. In exchange, it uses memory all the time.

### 1.5 Sending files

- **From Linux to Android:** from the Manager (**Send files**). The file arrives in Android's
  `Download` folder and shows up in the galleries.
- **From Android to Linux:** tap **Share** in Android. If there is a list of targets, choose
  **Linux**. When it is the only compatible target, Android may send the file directly, without
  showing the list. The file arrives in Linux's Downloads folder, with the notice "Received from
  Android".

---

## 2. Technical details

Code paths are relative to `src/multipak` (the app) or `third_party/waydroid` (the runtime).

### 2.1 Module overview

| Module | Role |
| --- | --- |
| `android/instances.py` (`ensure_runtime`, `create`, `upgrade`, `remove`, `register_shortcut`, `set_keep_ready`) | containers, the container shortcut and "Start at login" |
| `android/instances_helper.py` | privileged installation of the runtime and the root service |
| `android/settings.py`, `kirigami/android_settings.py`, `kirigami/AndroidSettings.qml` | each app's preferences window |
| `kirigami/AndroidEnvironmentsPage.qml`, `kirigami/android_environments.py` | Android containers in the MultiPak containers section |
| `multipak-waydroid`, `multipak_instance.py` | the command and each container's context |
| `multipak_session.py` | authenticated sessions and each container's sockets |
| `multipak_desktop.py` | language, time zone, theme and `diagnose` |
| `multipak_input.py` | mouse as touch, arrow keys, virtual keyboard, volume and the helper app |
| `multipak_files.py`, `multipak_outbox.py` | file transfers in both directions |
| `data/scripts/waydroid-net.sh` | each container's network |
| `tools/services/user_manager.py`, `tools/services/notification_manager.py` | app shortcuts and notifications |

The changes to Waydroid's files are marked "MultiPak" in the code and listed in
`third_party/waydroid/MULTIPAK-NOTICE`.

### 2.2 The runtime and the system's Waydroid

- The runtime is at `/usr/local/bin/multipak-waydroid`, and each container is an instance of it
  (`--instance <id>`), with the folder `/var/lib/multipak-waydroid/instances/<id>`. One root service
  per container (`multipak-waydroid@<id>.service`) starts with the computer. The user's session
  runs in the `multipak-android-session-<id>` unit.
- Only the container's owner (or root) can start the session and call the service. Each container
  has its own D-Bus name (`id.waydro.MultiPak.Container.<id>`) and its own binderfs.
- Before preparing a container, `android/instances.ensure_runtime` checks the system's Waydroid:
  the `waydroid` command must exist, LXC must be 3 or newer (`lxc-info --version`) and the
  `gbinder` module must load in the system's Python. If anything is missing, the Wizard and the
  MultiPak containers section show the same Distrobox window (`containers/distrobox_setup.py`):
  install with `rpm-ostree install waydroid`, restart, wait for an update in progress or, without
  `rpm-ostree`, **See how** (`https://docs.waydro.id/usage/install-on-desktops`).
- **SELinux and AppArmor:** with SELinux on and Fedora's Waydroid policy installed, the container
  uses its contexts (`container_runtime_t` and `waydroid_rootfs_t`), without changing the
  computer's policy. With an LXC built without AppArmor, the AppArmor options are left out of the
  configuration.
- `bugreport` and `first-launch` are not available, and the computer's `waydroid-sensord` is not
  started.

### 2.3 Each container's network

- Each container has its own bridge, `mpw<id>`, on its own subnet `10.203.N.0/24` (the computer
  takes `10.203.N.1`).
- Its own `dnsmasq` hands out the address (DHCP) and answers DNS only on that bridge.
- Outgoing traffic goes through NAT, with nftables tables named after the container.
- **firewalld (Fedora, Bazzite and others):** an interface without a zone falls into the default
  zone, which blocks DHCP (port 67) and DNS (port 53), and Android has no internet. So, while the
  container runs, MultiPak puts the bridge in the `trusted` zone and takes it out when the network
  goes down. The change is runtime only, is not saved in the firewall configuration and does not
  touch the system Waydroid's `waydroid0`. If firewalld is reloaded with the container open, the
  bridge returns to the `trusted` zone at the next start.

### 2.4 The helper app

**MultiPak Android Controller** (`io.github.blacksignum.multipak.controller`, code in
`android/controller`): MultiPak's app inside each container, called "the helper app" in the rest
of this text. It turns arrow keys into gestures (the `ArrowService` accessibility service) and
sends files shared in Android to Linux (`ShareActivity`, section 2.7). It does not appear in the
app drawer. The session installs or updates it after answering Android's unlock notification, when
it is not installed yet or when the APK's SHA-256 changed. File sharing is available as soon as
that installation finishes, still in the first session.

### 2.5 Desktop integration

- **App shortcuts** (`user_manager.py`): `multipak-waydroid.<id>.<package>.desktop`, named
  "App (container)", with an `Exec` that opens the app in the right container and
  `StartupWMClass=waydroid.<package>`, the name the compositor gives the app's window. The "App
  Settings" action opens the app's info in the same container. Shortcuts follow the installed
  packages, and each container's stale ones are deleted.
- **Icons in the Manager:** the shortcut points to the icon in
  `/var/lib/multipak-waydroid/instances/<id>/…`, outside your home folder. The MultiPak Flatpak
  can only read your home folder, so the Manager reads that icon with a command on the system and
  keeps a copy (`icon.png`) with the app's record.
- **Container shortcut** (`register_shortcut`): `multipak-waydroid-<id>.desktop`, "Waydroid
  (container)", which starts Android and runs `show-full-ui`.
- **Notifications** (`notification_manager.py`): the notification carries the matching container's
  shortcut (`multipak-waydroid.<id>.<package>`). Only Android 13 images (LineageOS 20) forward
  notifications to the desktop.
- **Language and time zone** (`multipak_desktop.sync`): when Android is ready, MultiPak copies the
  desktop's language (`LC_ALL`, `LC_MESSAGES` or `LANG`) and time zone (`TZ` or
  `/etc/localtime`) to it, only when they differ. The change applies from the next start.
- **Light or dark theme:** the session reads the desktop's choice through the portal
  (`org.freedesktop.appearance` `color-scheme`: 1 is dark, 2 is light; 0, no preference, leaves
  Android as it is) and asks the root service's `NightMode`, which runs one of two fixed commands
  (`cmd uimode night yes` or `no`). It applies at once. The session also listens for the portal's
  `SettingChanged` signal and switches Android's theme when the desktop's changes.
- **Volume:** the first time each container is ready, the session asks the root service's
  `MediaVolumeMax`, which only runs fixed commands (`cmd media_session volume --stream 3`), to set
  media to maximum. Android 13 reports the scale with `--get`; Android 11 only reports it when it
  refuses a `--set 999`, which changes nothing. The `media_volume_max` mark in
  `input-preferences.json` makes this happen once; if you change the volume in Android later, your
  choice stays.
- **Per-app preferences** (`multipak-waydroid --instance <id> app-config get|set <package>
  [--touch on|off] [--arrows on|off]`): mouse as touch goes into the `persist.waydroid.fake_touch`
  list, which Android limits to 91 bytes. Arrow keys go into the `multipak_arrow_packages` list in
  Android's secure settings, and the helper app's `ArrowService` stays on while the list has any
  app. Other accessibility services are preserved. The preferences window opens next to the app
  (`app launch`; `--no-settings` does not open it).
- **Virtual keyboard** (`multipak-waydroid --instance <id> keyboard get|on|off`): writes
  `Settings.Secure show_ime_with_hard_keyboard`. The choice is kept in the container's preferences,
  applied at once if Android is running and again each time an app opens; a change made inside
  Android lasts only until the next app opens.
- **Start at login:** writes `~/.config/autostart/multipak-android-<id>-ready.desktop`, which starts
  the Android session in the background when the desktop starts, with the same unit the Manager
  uses. The root service already started with the computer, so no password is needed. The memory
  use shows on the container's card. Turning it off only deletes the file; removing the container
  also deletes it.

### 2.6 Android properties and disk protection

- **Android properties:** each container's `waydroid_base.prop` gets
  `debug.sf.nobootanimation=1` (no boot animation), `config.disable_networktime=true` (the time
  comes from the desktop) and `config.disable_otadexopt=true` (no app optimization from Android's
  OTA updates). An empty file mounted over `/system/etc/init/perfetto.rc` keeps the tracing
  services from starting. The runtime only generates these files when the container is created or
  updated: for an existing container, use **Update container**.
- **Protecting the computer's disk** ([Waydroid issue 2438](https://github.com/waydroid/waydroid/issues/2438)): LineageOS 20 sends the
  `F2FS_IOC_SHUTDOWN` ioctl (`0x8004587d`) on shutdown when `/data` is f2fs. Since the container's
  `/data` is a computer folder bind-mounted into it and the container has `sys_admin`, on a computer
  with f2fs this would shut down the computer's own file system. `waydroid.seccomp` denies that
  ioctl (`EPERM`), with a 32-bit mask on the number. It applies to new containers and to those that
  go through **Update container**, which copies the seccomp again.

### 2.7 Sending files

MultiPak transfers individual files between Linux and Android.

**Linux → Android.** The file arrives in Android's `Download` folder and shows up in apps and
galleries.

- **Manager:** container → ⋮ → **Send files** opens the file chooser and then a window with the
  progress bar ("Sending to X", "Done", which closes by itself) and **Cancel**.
- **Command line:** `multipak-waydroid --instance <id> send FILE...` (`--progress` replaces the
  notices with `START`/`PROGRESS`/`DONE`/`ERROR` lines, which the Manager reads).
- With Android off, sending only warns: "Android is off. Start a session to send files." When
  frozen, it is thawed to receive and frozen again at the end.
- Files only: folders are refused with a notice. A name that already exists in `Download` gets
  `(1)`, `(2)`…
- **How it works** (`multipak_files.py`): the command, as the user, opens the file and a pipe, and
  passes only the pipe to the root service (`SendFile`, D-Bus `hst`, owner only). Root checks that
  it is a readable pipe (it never reopens it), checks the name (no `/`, no control characters, up
  to 255 bytes) and hands the pipe to an `sh` inside Android, as the `shell` user (2000) with the
  `media_rw` group (1023; without it, the FUSE view refuses the write, and `lxc-attach` gives no
  extra groups), which writes `/mnt/user/0/emulated/0/Download/<name>` through MediaProvider's FUSE
  view. Name and size go as arguments, never in the script's text. The script does not overwrite
  files (`set -C`) and deletes the file if the final size is not the announced one: that is how
  **Cancel** (the command closes the pipe before the end) leaves no half file. One transfer at a
  time.
- What the `shell` user writes does not enter MediaStore on its own (as with `adb push`), so root
  asks for a scan of that file only (`content call --uri content://media/ --method scan_file`, a
  fixed command, up to 30 s). If it fails, the file is already there and the transfer counts; it
  just takes longer to show up in galleries.

**Android → Linux.** When you tap **Share**, Android may open the helper app directly when
**Linux** is the only compatible target. If the chooser appears, choose **Linux**. The file
arrives in Linux's Downloads folder, with the notice "Received from Android".

- The helper app opens each shared file (only `content://` addresses, so another app cannot make
  it send the helper's own private files), copies it to `files/<n>.part` and renames it to
  `files/sent/<ms>-<random>-<name>` when done. Text shared without a file becomes `Android.txt`. Up
  to 16 files waiting.
- The root service watches `files/sent` and emits the D-Bus signal `FilesWaiting`, with no data;
  the session calls `TakeFiles()` (owner only), which opens each file without following links,
  requires a regular file with a single link and the helper's Android user as owner, checks the
  name, deletes the file and returns the name and the open file (D-Bus `a(sh)`). The rest of the
  folder is deleted.
- The session copies to the `xdg-user-dirs` Downloads folder under a new name (`O_EXCL`, without
  following links; `(1)`, `(2)`… if the name exists), each file in a thread, and refuses if less
  than 1 GiB would remain free.

### 2.8 Troubleshooting

- `multipak-waydroid --instance <id> diagnose`: shows, in JSON, whether the image and the desktop
  support notifications, the gbinder version, and the desktop's and Android's language and time
  zone.
- `journalctl --user -u multipak-android-session-<id>`: the user's session.
- `journalctl -u multipak-waydroid@<id>`: the container's root service.
- `~/.local/share/multipak/android-instances/<id>/input-preferences.json`: the container's
  preferences.
- `~/.local/share/multipak/installations/<id>/installation.log`: each app installation's log.
