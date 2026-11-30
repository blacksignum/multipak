<p align="center"><img src="src/multipak/kirigami/assets/multipak.svg" alt="MultiPak" width="128"></p>

<h1 align="center">MultiPak 1.1.0</h1>

<p align="center"><strong>English</strong> | <a href="README.pt-BR.md">Português (Brasil)</a></p>

<p align="center">MultiPak is a graphical tool for atomic Linux systems that installs packages in multiple formats without modifying the base system. Just open a package file, and the Installation Wizard handles the rest.</p>

<hr>

<h3 align="center">Features</h3>

<hr>

- **Automatically installs distribution packages** and their dependencies in Distrobox
  containers. The supported distributions are in the table below.
- **Installs snaps without snapd**, from a file, a link or the Snap Store, background
  services included.
- **Runs AppImages**, offering to install the dependencies your system lacks.
- **Installs Android apps** in separate Android 11 or 13 containers using Waydroid.
- **Integrates Android with your desktop:** apps use your language, time zone and light
  or dark theme, and files move between Android and Linux in both directions. For each
  app, choose whether the mouse acts as touch and the arrow keys as swipe gestures.
- **Manages its containers in one place:** see the apps in each one, update, stop,
  restart or remove Distrobox containers, and create or remove Android containers.
- **Always up to date:** new distribution releases show up on their own, without a
  MultiPak update (except Slackware, Pisi Linux and Android).
- **Shows everything before installing**: the application, the container and how sure
  MultiPak is about the choice.
- **Looks for a Flatpak alternative** in your app store (Bazaar, GNOME Software or KDE
  Discover).

<hr>

<h3 align="center">Supported packages</h3>

<hr>


<div align="center">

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

</div>

\* Alpine packages and Android apps share the `.apk` extension; MultiPak tells them apart
by their contents.

<hr>

<h3 align="center">Screenshots</h3>

<hr>

<p align="center"><img src="docs/screenshots/1.1.0/overview.png" alt="MultiPak Application Manager and Installation Wizard"></p>

<hr>

<h3 align="center">Installation</h3>

<hr>

MultiPak is a single Flatpak with both the Installation Wizard and the Application
Manager.

1. Download the `.flatpak` file from [Releases](https://github.com/blacksignum/multipak/releases).
2. Open it with a Flatpak installer, such as Bazaar, Discover, GNOME Software or
   Warehouse, and click **Install**.

<hr>

<h3 align="center">Updates</h3>

<hr>

Signed updates arrive through your app store, like any other Flatpak. MultiPak tells you
when a new version is out, and you can ask to be reminded later. A required security
update blocks new installations until MultiPak is updated; you can still see and
uninstall your applications.

<hr>

<h3 align="center">Compatibility</h3>

<hr>

MultiPak focuses on Universal Blue (Bazzite, Aurora and Bluefin) and Fedora Atomic Desktops
(Silverblue and Kinoite). It is developed on Bazzite and tested on all of them. It may also
work on openSUSE (Kalpa and Aeon), KDE Linux and other distributions, including non-atomic
ones, but has not been tested there yet.

Some formats need more than what the Flatpak already provides:

- **Distribution packages:** Distrobox 1.8 and Podman 5 or later, running without root.
  On rpm-ostree systems without Distrobox, MultiPak offers to install it; this may ask for
  your password and needs a restart.
- **RPM without a container:** rpm-ostree systems only.
- **Android apps:** Waydroid and a Wayland session. On rpm-ostree systems without Waydroid,
  MultiPak offers to install it; this may ask for your password and needs a restart.
  Creating a container asks for your password and downloads Android images.
  [See how the Waydroid integration works.](docs/howwaydroidintegrationworks.md)

<hr>

<h3 align="center">Important notes</h3>

<hr>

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

<hr>

<h3 align="center">Documentation</h3>

<hr>

- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Local development](docs/development.md)
- [Architecture](docs/architecture.md)

<hr>

<h3 align="center">License</h3>

<hr>

MultiPak is licensed under `GPL-3.0-only`. Third-party components keep their own licenses.

See [LICENSE](LICENSE) and [NOTICE](NOTICE) for the license and attribution.
