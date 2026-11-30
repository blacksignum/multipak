# Changelog

## 1.1.0

### New package formats

- Alpine Linux packages (`.apk`). [See how it works.](docs/howalpinecompatibilityworks.md)
- Android apps (`.apk`, `.apkm`, `.apks`, `.xapk`). [See how it works.](docs/howandroidcompatibilityworks.md)
- Gentoo binary packages (`.gpkg.tar`). [See how it works.](docs/howgentoocompatibilityworks.md)
- Pisi Linux packages (`.pisi`). [See how it works.](docs/howpisicompatibilityworks.md)
- Puppy Linux packages (`.pet`). [See how it works.](docs/howpuppycompatibilityworks.md)
- RPM packages for Mageia, openSUSE and ALT Linux (`.rpm`). [See how it works.](docs/howrpmcompatibilityworks.md)
- Slackware packages (`.txz`, `.tgz`). [See how it works.](docs/howslackwarecompatibilityworks.md)
- SliTaz packages (`.tazpkg`). [See how it works.](docs/howslitazcompatibilityworks.md)
- Snaps (`.snap`). [See how it works.](docs/howsnapcompatibilityworks.md)
- Solus packages (`.eopkg`). [See how it works.](docs/howsoluscompatibilityworks.md)
- Void Linux packages (`.xbps`). [See how it works.](docs/howvoidcompatibilityworks.md)

### Waydroid integration

- MultiPak now integrates Waydroid into its workflow via a bundled, modified Waydroid
  1.6.3 runtime. You can create separate Android 11 or 13 containers, each with its own
  apps and data, and manage them directly in the Application Manager. Waydroid must be
  installed on your system; MultiPak neither initializes it nor changes its settings.
- Android apps follow the desktop language, time zone and light or dark theme.
- For each Android app, choose whether the mouse acts as touch input and arrow keys
  act as swipe gestures.
- File transfer now works between Android and Linux: send files from the Application
  Manager, and from Android using its Share menu.
- Offer ARM translation for apps that need it. The component is downloaded
  separately and configured when you confirm installation (Android 13 on `x86_64`
  with SSE4.2).

[See how it works.](docs/howwaydroidintegrationworks.md)

### Snaps

- Install and run Snaps without snapd.
- Update Snaps from the Application Manager or revert to the previous version.
- Review and approve new permissions before updating a Snap.

### New features for AppImages

- Detect missing AppImage libraries and Python modules in two steps: inspect the
  file without running it, then test the app for about 15 seconds in a temporary
  container without network access or access to your files. Install missing
  dependencies from Fedora or PyPI into a shared container.
- AppImages can now be updated from the Application Manager, using the update address
  inside the AppImage, its project page or a link you provide.
- When the AppImages' container is renamed or deleted, the Application Manager offers to
  repair or delete it.

[See how it works.](docs/howappimagecompatibilityworks.md)

### Application Manager

- A new layout with a side bar, close to the style of KDE System Settings.
- Manage the Distrobox and Waydroid containers created by MultiPak in one place.
  View the apps installed in each container and update, stop, restart or remove
  Distrobox containers.
- Snap services: manage the background services of installed snaps.
- Group applications by update status and show which apps will be affected
  before updating a shared container.

### Containers

- MultiPak now only manages the containers it created.
  [See how it works.](docs/howcontainermanagementworks.md)

### MultiPak updates

- Flatpak updates migrate MultiPak to its new BlackSignum app ID, preserving
  application data and future updates.

### Fixes

- Fix “file not found” errors when opening packages in the Flatpak.
- Fix Snap and type 2 AppImage installation with squashfs-tools 4.6
  in native installations.
- Preserve AppImage shortcuts when upgrading a native MultiPak installation,
  including after Python version changes.
- Only “Remind me later” postpones update reminders; closing the notice does not.
- Hide “Show details” when it would only repeat the error message.
- Show application icons in the launcher and the Application Manager for apps installed in containers.
- Show the installer's own icon in the taskbar.

## 1.0.3

- Fix RPM inspection in the Flatpak by installing the bundled RPM libraries
  in the runtime library search path.

## 1.0.2

- Fix an error that prevented the Flatpak from opening signed RPM packages,
  such as Google Chrome.
- Require removal of the old 1.0.0 Alpha 1 Flatpak and migrate its file
  associations and AppImage shortcuts.
- Correct the KDE runtime name and Kirigami version shown in About.
- Minor text corrections.

## 1.0.1

**Upgrading from 1.0.0 Alpha 1**

MultiPak 1.0.1 uses a new Flatpak app ID. Uninstall the old MultiPak before
installing 1.0.1 to avoid duplicate launcher entries and file associations that
still point to the old installer. Uninstalling the old Flatpak without deleting
its data preserves your containers and installation records. AppImage shortcuts
created by the Alpha may need to be migrated to the new Flatpak.

### MultiPak updates

- Add support for signed Flatpak updates through the system's software store.
- Show update notices in the manager and installer, with an option to postpone
  regular reminders for 24 hours.
- Require a security update before allowing new installations on versions marked
  as unsafe.

### Security

- Fix a security issue in shortcut creation.
- Prevent RPMs with misleading information from being identified as another package.
- Prevent AppImage installation from running the application's code before you
  choose to open it.
- Reject AppImages with unsafe internal file names.
- Ensure that direct system RPM installations use the verified package, even if
  the file changes while waiting for authorization.
- Prevent the privileged installer script from being replaced while authorization is pending.

### Reliability

- Preserve existing home folders when cancelling a container installation.
- Skip invalid application shortcuts without failing the installation.
- Report insufficient disk space during package installations.
- Keep package files openable when file association settings fail.
- Prevent container updates from overlapping other MultiPak operations.
- Keep temporary package files in a private directory and recognize older operations during cleanup.
- Handle container-owned files when removing a managed home folder.

### Interface

- Add an Install applications option to the Application Manager.
- Combine file type and language preferences on a single settings page.
- Show each application's icon in the uninstall list, using a generic icon when
  the application's own icon is unavailable.
- Redesign the About window.
- Use the same interface icons across Linux desktops.
- Show download progress during Distrobox installation and updates.
- Search for applications in Bazaar, GNOME Software or KDE Discover.
- Include the RPM inspection tool in the Flatpak package.
- Offer to install missing Distrobox through rpm-ostree.
- Keep System language selected by default in the language settings.
- Minor text corrections.

## 1.0.0 Alpha 1

- Initial release with a native Kirigami interface.
- Install RPM, DEB and compiled Arch Linux packages in Distrobox containers.
- Integrate type 1 and type 2 AppImages with managed copies and desktop shortcuts.
- Create standard or custom containers and reuse compatible existing containers.
- Manage registered applications and update MultiPak containers in the background.
- Offer to delete a MultiPak container after its last registered application is removed,
  with an optional checkbox to delete its managed home folder. Base images are preserved.
- Configure per-user file associations and interface language, with English and
  Brazilian Portuguese support.
- Install and remove RPM packages directly through rpm-ostree, with restart status.
