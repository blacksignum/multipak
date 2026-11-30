# How MultiPak manages Distrobox containers

*MultiPak 1.1.0. Translated from the [Portuguese version](howcontainermanagementworks.pt-BR.md), which is the reference text.*

---

## 1. In plain terms

### 1.1 What is a MultiPak container?

MultiPak installs Linux packages in Distrobox (Podman) containers: one per distribution and
release, such as `MultiPak-Fedora-43` or `MultiPak-Ubuntu-24.04`. Several applications from the
same distribution share the same container. Each container has its own home folder, separate from
yours, and the applications' shortcuts go to the desktop menu, each with its application's icon.
The exception is the AppImage
container, which uses your home folder, like any AppImage.

MultiPak only treats as its own the containers **it created itself**. A container created by you,
by Distrobox or by another tool is never picked automatically, does not appear in the containers
section and is never updated or removed by MultiPak, even if its name looks like one of MultiPak's.
The only way to use it is to choose it on purpose in the **Advanced settings**, under **Use an
existing container**.

### 1.2 Names

- Each distribution has a default container name. If that name is already taken by a container
  that is not MultiPak's, MultiPak leaves that container alone and creates its own with the next
  free name: `C2-MultiPak-Fedora-43`, then `C3-…`, and so on.
- In later installations, the default is MultiPak's container with the lowest number for that
  distribution and release.
- In **Create a custom container**, you choose the name: up to 63 characters, unaccented letters,
  numbers, dots, hyphens and underscores, not starting with a dot, hyphen or underscore. Names
  starting with `MultiPak` (or `C2-MultiPak`…) are reserved.
- The AppImage container (`MultiPak-AppImages`) follows the same naming rules, but is never used
  to install packages.

### 1.3 The MultiPak containers section

It is under **Application Manager → MultiPak containers** and gathers the Distrobox and Android
containers. [See how to manage Android containers](howwaydroidintegrationworks.md#13-the-multipak-containers-section).

- Each MultiPak Distrobox container appears on a card, with its state, distribution and CPU and
  memory use.
- **Start**, **Stop** and **Restart container** turn the container on and off.
- **Update container** updates all its packages, with Distrobox's own command.
- **View applications** lists the applications installed in it, with **Open** and **Recreate
  shortcut**.
- **Remove container** deletes the container (section 1.4).
- In **Create custom container → Linux (Distrobox)**, you create an empty container with the name
  and distribution you choose.

### 1.4 Removing

- When you uninstall the last application of a MultiPak container, the Manager asks whether you
  also want to remove the container.
- **Remove container** shows the applications registered in it and asks for confirmation. The
  shortcuts, icons and records of those applications go with it.
- The container's home folder is kept unless you check **Also delete the container's home
  folder**. Files outside it, inside the container, are deleted. The distribution's base image is
  kept, so it does not have to be downloaded again.
- MultiPak does not see programs installed in the container by other means. They go with the
  container.

### 1.5 When a MultiPak container is renamed or deleted

If someone renames or deletes a MultiPak container from outside:

- its applications stay in the Manager, with the notice **"Container not found: it was deleted or
  renamed"**;
- MultiPak **removes nothing on its own**: you decide what to do;
- a new container that someone creates with the old name is not MultiPak's and is never used or
  updated by mistake.

You have two ways out:

- **Uninstall** the application: removes only the shortcut and MultiPak's record. Nothing inside
  any container is deleted.
- **Give the container its original name back** (for example, with `podman rename`): MultiPak
  recognizes it again and the applications return to normal.

The AppImage container has one more option, **Repair**, explained in the
[AppImage how-to](howappimagecompatibilityworks.md) (section 1.6).

---

## 2. Technical details

Code paths are relative to `src/multipak`.

### 2.1 Module overview

| Module | Role |
| --- | --- |
| `containers/environments.py` (`discover`, `container_names`) | existing containers and names in use |
| `models.py` (`ExistingEnvironment`, `valid_environment_name`, `reserved_environment_name`) | ownership, the `C<n>-` number and naming rules |
| `containers/environment_choices.py` (`default_environment`, `free_container_name`, `custom_name_error`) | choice of container and name |
| `engine.py` (`_create`) | creation, with the labels |
| `containers/manager.py` | ownership record, removal, `abandoned` and `forget` |
| `containers/dashboard.py` | MultiPak containers section: list, actions, creation and shortcuts |
| `kirigami/distrobox_containers.py`, `kirigami/DistroboxContainers.qml` | the section's interface |
| `updates.py` (`upgrade_command`) | `distrobox upgrade` |
| `appimage/container.py` (`ensure_container`, `_reclaim`) | the AppImage container |

### 2.2 How MultiPak recognizes its containers

- `engine._create` creates the container with `distrobox create --home <folder> --no-entry` and
  the Podman label `io.github.multipak.transaction=<installation ID>`. Containers with a name
  chosen by the user also get `io.github.multipak.custom-name=1`, those with a MultiPak home folder
  `io.github.multipak.shared-environment=1`, and full variants (such as full Slackware)
  `io.github.multipak.full-environment=1`.
- `containers/manager.remember_container` writes `environments/<name>/container.json`, with the
  name, ID (64 hexadecimal characters), owner and home folder. The record is kept apart from the
  installation, so ownership survives the removal of the first application.
- `ExistingEnvironment.multipak_number` only gives a number to a container with the owner label
  and the name MultiPak gave it: the default (1) or `C<n>-` (n ≥ 2). A similar name alone is never
  enough.

### 2.3 Names

- `container_names()` lists **all** names in use in Podman, created by Distrobox or not.
- `free_container_name()` returns the default name or the lowest free `C<n>-`.
- `default_environment()` picks, among MultiPak's numbered containers for that distribution and
  release, the one with the lowest number. `MultiPak-AppImages` is never the default.
- Custom names: `valid_environment_name` (`[A-Za-z0-9][A-Za-z0-9_.-]{0,62}`) and
  `reserved_environment_name` (`^(C<n>-)?MultiPak`, case-insensitive). In the section, spaces in the
  name become hyphens before the check.
- **Use an existing container** offers the Distrobox containers compatible with the chosen
  distribution and release (`kirigami/configuration.py`).

### 2.4 The MultiPak containers section (`containers/dashboard.py`)

- `discover` reads `podman ps --all --filter label=manager=distrobox` and keeps only the
  containers whose owner label is a valid ID. If there is a `container.json`, the ID and owner
  must match it.
- Before each action, `verified` checks identity and ownership again (`manager._inspect`: ID,
  name, the `manager=distrobox` label and owner). If anything changed, the action is refused and
  the container is left as it is.
- Actions: `podman start`, `podman stop --time 10`, `podman restart --time 10` and, to update,
  `distrobox upgrade <name>`. CPU and memory use come from `podman stats --no-stream`, only for
  running containers.
- `create` creates an empty container through the same path as installations, with the record
  and rollback on failure.

### 2.5 Shortcuts and icons

- After installation, `guest.py` reads, inside the container, the package's shortcuts and the icon
  the shortcut names, among the package's own files (`/usr/share/icons/…/apps/` or
  `/usr/share/pixmaps/`): an SVG, or the largest PNG up to 512 px.
- `desktop.export_icons` copies that icon to `~/.local/share/icons/hicolor/<size>/apps/`, under the
  name the shortcut uses. An existing icon with that name is not replaced.
- The record keeps the copied icons (`exported_icons`). They go with the application, unless
  another installed application uses the same name.
- The wizard's summary shows the icon read from the package file, in the background and within a
  limit (8 s or 512 MB). Large packages show the generic icon there.

### 2.6 Removal

- When an application is uninstalled, `uninstall_application` removes the application first. It
  then offers the container if it is MultiPak's (a record, creation by the same installation, or a
  container shortcut with the same ID), if it still exists with the same identity and if no other
  record uses it.
- `remove_container` requires the confirmed application list to be the current one, runs
  `podman rm --force --time 2 <ID>` and checks that the container is gone. The home folder is
  deleted only if MultiPak created it, it is mounted in that container and no other container uses
  it. The base image is not removed.

### 2.7 Renamed or deleted container

- Each application installed in a container stores its ID and name. `abandoned()` compares them
  with `podman ps --all`. If the ID no longer exists, or exists under another name, the application
  gets the "Container not found" notice.
- Nothing is removed at that point. Podman can answer wrongly for a moment (storage moved, a failed
  migration), and deleting records based only on that answer could lose good records. If Podman
  does not answer, nothing is marked.
- In that case, uninstalling calls `forget()`, which removes the shortcuts and MultiPak's record
  and touches no container.
- Since the ID does not change when the container is renamed, giving the original name back is
  enough for the application to return to normal at the next check.
- The AppImage container is handled separately, in `appimage/container.py`: when renamed, it gets
  back (`_reclaim`) the default name or the lowest free one the next time it is used; when deleted,
  the Manager offers to recreate it and reinstall the dependencies.

### 2.8 How this differs from plain Distrobox

| Topic | Plain Distrobox | MultiPak |
| --- | --- | --- |
| Listing | `distrobox list` shows all | only containers with the owner label |
| Name taken | `distrobox create` refuses | uses the next free `C<n>-` |
| Updating | `distrobox upgrade` | the same, from the Manager |
| Removing | `distrobox rm` deletes what is asked | checks identity, ownership and applications; keeps the home folder and base image |
| Home folder | yours, by default | one of its own per container; the AppImage one uses yours |

### 2.9 Troubleshooting

- `podman ps --all --filter label=io.github.multipak.transaction`: MultiPak's containers.
- `podman inspect <name>`: the labels and ID.
- `~/.local/share/multipak/installations/environments/<name>/`: the `container.json` and the home
  folder (`home`).
- `~/.local/share/multipak/installations/<id>/installation.log`: each installation's log.
- `~/.local/share/icons/hicolor/<size>/apps/`: the copied icons. Each installation's record lists
  its own in `exported_icons`.
