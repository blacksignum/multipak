<p align="center"><img src="src/multipak/kirigami/assets/multipak.svg" alt="MultiPak" width="128"></p>

<h1 align="center">MultiPak 1.1.0</h1>

<p align="center"><strong>English</strong> | <a href="README.pt-BR.md">Português (Brasil)</a></p>

<p align="center"><strong>MultiPak</strong></p>

<p align="center">MultiPak is a graphical tool for atomic Linux systems that installs packages in multiple formats without modifying the base system. Just open a package file, and the Installation Wizard handles the rest.</p>

## Features

- **Automatically installs distribution packages** and their dependencies in Distrobox
  containers. The supported distributions are in the table below.
- **Installs snaps without snapd**, from a file, a link or the Snap Store, background
  services included.
- **Runs AppImages**, even those that need libraries your system lacks.
- **Installs Android apps** in separate Android 11 or 13 containers using Waydroid.
  Manage the containers in MultiPak and share files between Android and Linux.
- **Always up to date:** new distribution releases show up on their own, without a
  MultiPak update (except Slackware and Pisi Linux).
- **Shows everything before installing**: the application, the container and how sure
  MultiPak is about the choice.
- **Looks for a Flatpak alternative** in your app store (Bazaar, GNOME Software or KDE
  Discover) before you install.

### Supported packages

| Package | Extensions | How it works |
| :---: | :---: | :---: |
| RPM (Fedora, Mageia, openSUSE, ALT Linux) | `.rpm` | [↗](docs/howrpmcompatibilityworks.md) |
| DEB (Debian, Ubuntu) | `.deb` | [↗](docs/howdebcompatibilityworks.md) |
| Arch Linux | `.pkg.tar`, `.pkg.tar.zst`, `.pkg.tar.xz`, `.pkg.tar.gz`, `.pkg.tar.bz2` | [↗](docs/howarchcompatibilityworks.md) |
| Alpine Linux | `.apk`\* | [↗](docs/howalpinecompatibilityworks.md) |
| Void Linux | `.xbps` | [↗](docs/howvoidcompatibilityworks.md) |
| Solus | `.eopkg` | [↗](docs/howsoluscompatibilityworks.md) |
| Slackware | `.txz`, `.tgz`, `.tar.xz`, `.tar.gz` | [↗](docs/howslackwarecompatibilityworks.md) |
| Gentoo | `.gpkg.tar` | [↗](docs/howgentoocompatibilityworks.md) |
| Pisi Linux | `.pisi` | [↗](docs/howpisicompatibilityworks.md) |
| SliTaz | `.tazpkg` | [↗](docs/howslitazcompatibilityworks.md) |
| Puppy Linux | `.pet` | [↗](docs/howpuppycompatibilityworks.md) |
| Snap | `.snap` | [↗](docs/howsnapcompatibilityworks.md) |
| AppImage (types 1 and 2) | `.AppImage` | [↗](docs/howappimagecompatibilityworks.md) |
| Android | `.apk`\*, `.apkm`, `.apks`, `.xapk` | [↗](docs/howandroidcompatibilityworks.md) |

\* Alpine packages and Android apps share the `.apk` extension; MultiPak tells them apart
by their contents.

## Screenshots

### Application Manager
<p align="center"><img src="docs/screenshots/1.1.0/application-manager.png" alt="Application Manager"></p>

### Installation Wizard
<p align="center"><img src="docs/screenshots/1.1.0/installation-welcome.png" alt="Installation Wizard"></p>

### Installation settings
<p align="center"><img src="docs/screenshots/1.1.0/installation-settings.png" alt="Installation settings"></p>

### Installation summary
<p align="center"><img src="docs/screenshots/1.1.0/installation-summary.png" alt="Installation summary"></p>

### Installation progress
<p align="center"><img src="docs/screenshots/1.1.0/installation-progress.png" alt="Installation progress"></p>

### Installation completed
<p align="center"><img src="docs/screenshots/1.1.0/installation-completed.png" alt="Installation completed"></p>

## Installation

MultiPak is a single Flatpak with both the Installation Wizard and the Application
Manager.

1. Download the `.flatpak` file from [Releases](https://github.com/blacksignum/multipak/releases).
2. Open it with a Flatpak installer, such as Bazaar, Discover, GNOME Software or
   Warehouse, and click **Install**.

Or, in a terminal: `flatpak install --user multipak-1.1.0-x86_64.flatpak`

## Updates

Signed updates arrive through your app store, like any other Flatpak. MultiPak tells you
when a new version is out, and you can ask to be reminded later. A required security
update blocks new installations until MultiPak is updated; you can still see and
uninstall your applications.

## Compatibility

MultiPak focuses on Universal Blue (Bazzite, Aurora, and Bluefin) and Fedora Atomic
Desktops (Silverblue and Kinoite). It is developed on Bazzite and tested on all of them.
It may also work on openSUSE (Kalpa and Aeon) and KDE Linux, but it has not been tested
there yet.

Other Linux distributions, including non-atomic ones, may work if they have Distrobox 1.8
or later and rootless Podman. On rpm-ostree systems without Distrobox, MultiPak offers to
install it; this may ask for your password and needs a restart.

Direct RPM installation, without a container, is available only on rpm-ostree systems.

Snaps only need bubblewrap, which Flatpak already requires; snapd is not used. Before
installing a snap, MultiPak says what it cannot provide for it.

Android apps need Waydroid, a Wayland session, systemd and PolicyKit. MultiPak creates
its own Android 13 or Android 11 containers and neither initializes nor changes the settings
of the system's Waydroid; creating one asks for authorization and downloads Android images.
Optional ARM translation is available for Android 13 on x86_64.
[See how the Waydroid integration works](docs/howwaydroidintegrationworks.md).

## Important notes

- Install packages only from sources you trust. Distrobox containers and snaps share your
  home folder, devices and desktop session, so they are not a security sandbox.
- Android apps keep Android's own separation between apps and cannot see your home
  folder, but they share the network, display, sound and graphics card, and their
  container is started with system privileges, as with Waydroid.
- Direct RPM installation through rpm-ostree is a last resort: it can cause dependency
  conflicts, affect system updates and needs a restart.
- When you uninstall the last application of a container, MultiPak offers to delete the
  container. Its home folder is kept unless you choose otherwise.
  [See how MultiPak manages containers](docs/howcontainermanagementworks.md).

## Documentation

- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Local development](docs/development.md)
- [Architecture](docs/architecture.md)

## License

MultiPak is licensed under `GPL-3.0-only`. Third-party components keep their own licenses.

See [LICENSE](LICENSE) and [NOTICE](NOTICE) for the license and attribution.
