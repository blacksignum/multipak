# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Prepare signed Flatpak repository files for GitHub Pages, without uploading them."""

import argparse
import base64
import configparser
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "io.github.blacksignum.multipak"
RUNTIME_REPO = "https://dl.flathub.org/repo/flathub.flatpakrepo"


def validate_url(value):
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or any(c.isspace() for c in value)
        or ".." in url.path.split("/")
    ):
        raise ValueError("A fixed HTTPS repository URL is required")
    return value.rstrip("/") + "/"


def public_key_fingerprints(public_key):
    """Return the primary and subkey fingerprints encoded in a valid public key."""
    if not public_key or len(public_key) > 1024 * 1024:
        raise ValueError("A public signing key is required")
    with tempfile.TemporaryDirectory(prefix="multipak-public-key-") as home:
        imported = subprocess.run(
            ["gpg", "--homedir", home, "--batch", "--import"],
            input=public_key,
            capture_output=True,
            check=False,
            timeout=15,
        )
        if imported.returncode:
            raise ValueError("Only a valid public signing key may be published")
        listed = subprocess.run(
            ["gpg", "--homedir", home, "--batch", "--with-colons", "--list-keys"],
            capture_output=True,
            check=False,
            timeout=15,
        )
    if listed.returncode:
        raise ValueError("Only a valid public signing key may be published")
    return {
        line.split(":")[9].upper()
        for line in listed.stdout.decode("utf-8", errors="replace").splitlines()
        if line.startswith("fpr:") and len(line.split(":")) > 9 and line.split(":")[9]
    }


def descriptors(repo_url, public_key):
    repo_url = validate_url(repo_url)
    if not public_key or len(public_key) > 1024 * 1024:
        raise ValueError("A public signing key is required")
    with tempfile.TemporaryDirectory(prefix="multipak-public-key-") as home:
        checked = subprocess.run(
            ["gpg", "--homedir", home, "--batch", "--list-packets"],
            input=public_key,
            capture_output=True,
            check=False,
            timeout=15,
        )
    packets = checked.stdout.decode("utf-8", errors="replace")
    if checked.returncode or ":public key packet:" not in packets or ":secret" in packets:
        raise ValueError("Only a valid public signing key may be published")
    key = base64.b64encode(public_key).decode("ascii")
    common = f"Title=MultiPak\nUrl={repo_url}\nGPGKey={key}\n"
    return {
        "multipak.flatpakref": "[Flatpak Ref]\n"
        + common
        + f"Name={APP_ID}\nBranch=stable\nSuggestRemoteName=multipak\n"
        f"IsRuntime=false\nRuntimeRepo={RUNTIME_REPO}\n",
        "multipak.flatpakrepo": "[Flatpak Repo]\n"
        + common
        + "Homepage=https://github.com/blacksignum/multipak\n",
    }


def verify_repository(repository, public_key):
    """Check object integrity and trust only the supplied release key."""
    with tempfile.TemporaryDirectory(prefix="multipak-repository-check-") as directory:
        temporary = Path(directory)
        keyring = temporary / "release.gpg"
        keyring.write_bytes(public_key)
        verifier = temporary / "repo"
        commands = [
            ["ostree", f"--repo={repository}", "fsck"],
            ["ostree", f"--repo={verifier}", "init", "--mode=archive-z2"],
            [
                "ostree",
                f"--repo={verifier}",
                "remote",
                "add",
                "--set=gpg-verify=true",
                "--set=gpg-verify-summary=true",
                f"--gpg-import={keyring}",
                "release",
                repository.as_uri(),
            ],
            [
                "ostree",
                f"--repo={verifier}",
                "pull",
                "--mirror",
                "--commit-metadata-only",
                "--untrusted",
                "release",
            ],
        ]
        for command in commands:
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if result.returncode:
                raise ValueError(f"Invalid signed Flatpak repository: {result.stderr.strip()}")
        installation = temporary / "flatpak"
        environment = dict(
            os.environ, FLATPAK_USER_DIR=str(installation), XDG_CACHE_HOME=str(temporary / "cache")
        )
        remotes = subprocess.run(
            ["flatpak", "remotes", "--user", "--columns=name"],
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        if remotes.stdout.strip() or not (installation / "repo/config").is_file():
            raise RuntimeError("Flatpak discarded the disposable verification directory")
        # Pin only this disposable verifier's URL, so an unpublished migration
        # destination cannot redirect the signature check away from these files.
        subprocess.run(
            [
                "ostree",
                f"--repo={installation / 'repo'}",
                "remote",
                "add",
                "--set=gpg-verify=true",
                "--set=gpg-verify-summary=true",
                "--set=url-is-set=true",
                f"--gpg-import={keyring}",
                "release",
                repository.as_uri(),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        result = subprocess.run(
            ["flatpak", "remote-ls", "--user", "release"],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise ValueError(f"Invalid signed Flatpak index: {result.stderr.strip()}")


def prepare(repository, output, repo_url, public_key, version):
    repo_url = validate_url(repo_url)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Only stable releases can be published to the stable repository")
    repository, output = repository.resolve(), output.resolve()
    if (
        output == repository
        or output.is_relative_to(repository)
        or repository.is_relative_to(output)
    ):
        raise ValueError("The publication directory must be separate from the repository")
    config = configparser.ConfigParser()
    config.read(repository / "config")
    if config.get("core", "mode", fallback="") != "archive-z2":
        raise ValueError("An archive-z2 Flatpak repository is required")
    # summary.sig is an OSTree GVariant container ("ostree.gpgsigs"), not a raw
    # detached GPG signature; build_flatpak.py produces it via flatpak build-update-repo.
    for name in ("summary", "summary.sig"):
        if not (repository / name).is_file() or not (repository / name).stat().st_size:
            raise ValueError("The repository summary must be signed before publication")
    if any(path.is_symlink() for path in repository.rglob("*")):
        raise ValueError("The Pages repository must not contain symbolic links")
    files = descriptors(repo_url, public_key)
    verify_repository(repository, public_key)
    output.mkdir(parents=True, exist_ok=False)
    shutil.copytree(repository, output / "repo", ignore=shutil.ignore_patterns(".lock", "tmp"))
    for name, content in files.items():
        (output / name).write_text(content)
    (output / "multipak.gpg").write_bytes(public_key)
    (output / ".nojekyll").touch()
    (output / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>MultiPak</title><h1>MultiPak " + html.escape(version) + "</h1>"
        '<p><a href="multipak.flatpakref">Install MultiPak</a></p>'
        "<p>Open this file with your software store. Future updates follow your "
        'system update preferences.</p><p><a href="multipak.flatpakrepo">'
        "Add the update repository</a></p>"
        '<p><a href="https://github.com/blacksignum/multipak/releases">'
        "Release downloads</a></p></html>\n"
    )


def write_policy(output, version, minimum, key, home, app_id=APP_ID):
    if not re.fullmatch(r"(?:[A-Fa-f0-9]{40}|[A-Fa-f0-9]{64})", key):
        raise ValueError("Use the complete GPG fingerprint")
    versions = (version, minimum)
    if any(not re.fullmatch(r"\d{1,8}\.\d{1,8}\.\d{1,8}", item) for item in versions):
        raise ValueError("Invalid release policy version")
    if tuple(map(int, minimum.split("."))) > tuple(map(int, version.split("."))):
        raise ValueError("Minimum supported version exceeds the published release")
    policy = output / "update-policy.json"
    policy.write_text(
        json.dumps(
            {
                "schema": 1,
                "app_id": app_id,
                "latest_version": version,
                "minimum_supported_version": minimum,
            },
            sort_keys=True,
        )
        + "\n"
    )
    subprocess.run(
        [
            "gpg",
            "--homedir",
            str(home),
            "--batch",
            "--local-user",
            key,
            "--armor",
            "--detach-sign",
            "--output",
            str(policy) + ".asc",
            str(policy),
        ],
        check=True,
        timeout=15,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repo-url", required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--gpg-key", required=True)
    parser.add_argument(
        "--gpg-homedir",
        type=Path,
        default=Path(os.environ.get("GNUPGHOME", Path.home() / ".gnupg")),
    )
    parser.add_argument("--policy-file", type=Path, default=ROOT / "packaging/update-policy.json")
    parser.add_argument(
        "--legacy-output",
        type=Path,
        help="Prepare the one-time personal Pages deployment for previous installations",
    )
    args = parser.parse_args()
    if args.legacy_output:
        legacy_output = args.legacy_output.resolve()
        for directory in (args.repository.resolve(), args.output.resolve()):
            if legacy_output.is_relative_to(directory) or directory.is_relative_to(legacy_output):
                raise ValueError("The legacy publication must use a separate directory")
    minimum = json.loads(args.policy_file.read_text())["minimum_supported_version"]
    public_key = args.public_key.read_bytes()
    if args.gpg_key.upper() not in public_key_fingerprints(public_key):
        raise ValueError("The --gpg-key fingerprint does not match --public-key")
    target = args.output.resolve()
    legacy_target = args.legacy_output.resolve() if args.legacy_output else None
    targets = [target] + ([legacy_target] if legacy_target else [])
    for path in targets:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Publication output already exists: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        directory = stack.enter_context(
            tempfile.TemporaryDirectory(
                prefix="multipak-publication-",
                dir=target.parent,
            )
        )
        output = Path(directory) / "pages"
        legacy_output = None
        if legacy_target:
            directory = stack.enter_context(
                tempfile.TemporaryDirectory(
                    prefix="multipak-legacy-publication-",
                    dir=legacy_target.parent,
                )
            )
            legacy_output = Path(directory) / "legacy"
        prepare(args.repository, output, args.repo_url, public_key, args.version)
        # Old releases validate their own ID at the original policy URL.
        write_policy(
            output,
            args.version,
            minimum,
            args.gpg_key,
            args.gpg_homedir,
            app_id="io.github.goulielmos_linux.multipak",
        )
        current_policy = output / "blacksignum"
        current_policy.mkdir()
        write_policy(current_policy, args.version, minimum, args.gpg_key, args.gpg_homedir)
        if legacy_output:
            # Keep the old policy URL and advertise the permanent repository URL.
            legacy = legacy_output / "multipak"
            legacy_output.mkdir(parents=True, exist_ok=False)
            shutil.copytree(output, legacy)
            (legacy_output / ".nojekyll").touch()
            # The repository page's links are relative to multipak/; the site root links there.
            (legacy_output / "index.html").write_text(
                '<!doctype html>\n<html lang="en">\n<meta charset="utf-8">\n'
                '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
                "<title>MultiPak updates</title>\n<h1>MultiPak updates</h1>\n"
                '<p><a href="multipak/">MultiPak Flatpak updates</a></p>\n</html>\n'
            )
            subprocess.run(
                [
                    "flatpak",
                    "build-update-repo",
                    "--no-update-appstream",
                    f"--gpg-sign={args.gpg_key}",
                    f"--gpg-homedir={args.gpg_homedir}",
                    f"--redirect-url={args.repo_url}",
                    str(legacy / "repo"),
                ],
                check=True,
            )

        if legacy_output:
            verify_repository(legacy_output / "multipak/repo", public_key)
        staged = [(output, target)]
        if legacy_target:
            staged.append((legacy_output, legacy_target))
        published = []
        try:
            for source, destination in staged:
                if destination.exists() or destination.is_symlink():
                    raise FileExistsError(
                        f"Publication output appeared during staging: {destination}"
                    )
                source.rename(destination)
                published.append(destination)
        except OSError:
            for destination in published:
                shutil.rmtree(destination)
            raise


if __name__ == "__main__":
    main()
