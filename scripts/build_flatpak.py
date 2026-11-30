#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Build a local Flatpak repository and an installable bundle."""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "io.github.blacksignum.multipak"
PREVIOUS_APP_ID = "io.github.goulielmos_linux.multipak"
PREVIOUS_BUNDLE_SHA256 = "51924aefb275cce602d245aab46ca6805e8e8802493aff659b250995b2d1a5bc"


def archive_local_source(root, destination):
    """Give flatpak-builder an archive it can also include in the Sources runtime."""
    config = tomllib.loads((root / "pyproject.toml").read_text())
    included = config["tool"]["hatch"]["build"]["targets"]["sdist"]["only-include"]
    with destination.open("wb") as output:
        with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w|") as archive:
                for name in sorted(included):
                    source = root / name
                    paths = sorted(source.rglob("*")) if source.is_dir() else [source]
                    for path in paths:
                        generated = (
                            destination.parent / name for name in ("repo", "build", "state")
                        )
                        if (
                            not path.is_file()
                            or path == destination
                            or any(path.is_relative_to(directory) for directory in generated)
                        ):
                            continue
                        relative = path.relative_to(root)
                        if {"__pycache__", ".pytest_cache", ".ruff_cache"}.intersection(
                            relative.parts
                        ):
                            continue
                        info = archive.gettarinfo(str(path), "multipak/" + relative.as_posix())
                        info.uid = info.gid = info.mtime = 0
                        info.uname = info.gname = ""
                        with path.open("rb") as stream:
                            archive.addfile(info, stream)


def local_source(source_archive):
    """The manifest source for the working tree's archive.

    flatpak-builder reuses a cached module while its sources look unchanged; the
    archive's checksum makes every change to the working tree rebuild MultiPak."""
    return {
        "type": "archive",
        "path": source_archive.name,
        "sha256": hashlib.sha256(source_archive.read_bytes()).hexdigest(),
    }


def version():
    return re.search(
        r'^__version__ = "([^\"]+)"', (ROOT / "src/multipak/__init__.py").read_text(), re.M
    ).group(1)


def verify_local_sources(repository, source_archive, architecture):
    """Check the exported Sources runtime, so builder warnings cannot hide omissions."""
    ref = f"runtime/{APP_ID}.Sources/{architecture}/stable"
    listing = subprocess.check_output(
        ["ostree", f"--repo={repository}", "ls", "--recursive", ref, "/files"],
        text=True,
    )
    paths = [
        line.rsplit(" ", 1)[-1]
        for line in listing.splitlines()
        if line.endswith("/" + source_archive.name)
    ]
    if len(paths) != 1:
        raise RuntimeError("The Sources runtime must contain the local MultiPak source archive")
    archived = subprocess.check_output(
        ["ostree", f"--repo={repository}", "cat", ref, paths[0]],
    )
    if archived != source_archive.read_bytes():
        raise RuntimeError("The Sources runtime contains different MultiPak sources")


def signing_options(key, home):
    if not re.fullmatch(r"(?:[A-Fa-f0-9]{40}|[A-Fa-f0-9]{64})", key):
        raise ValueError("Use the complete GPG fingerprint")
    return [f"--gpg-sign={key}", f"--gpg-homedir={home}"]


def add_previous_id(repository, bundle, signing):
    """Publish the old ref with Flatpak's signed app ID migration metadata."""
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != PREVIOUS_BUNDLE_SHA256:
        raise ValueError("Migration requires the official x86_64 Flatpak 1.0.3 bundle")
    with tempfile.TemporaryDirectory(prefix="multipak-previous-id-") as directory:
        previous = Path(directory) / "repo"
        subprocess.run(["ostree", f"--repo={previous}", "init", "--mode=archive-z2"], check=True)
        subprocess.run(
            ["flatpak", "build-import-bundle", "--no-update-summary", str(previous), str(bundle)],
            check=True,
        )
        subprocess.run(
            [
                "flatpak",
                "build-commit-from",
                f"--src-repo={previous}",
                f"--end-of-life-rebase={PREVIOUS_APP_ID}={APP_ID}",
                "--no-update-summary",
                *signing,
                str(repository),
                f"app/{PREVIOUS_APP_ID}/x86_64/stable",
            ],
            check=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/flatpak")
    parser.add_argument(
        "--local-source", action="store_true", help="Build the current working tree"
    )
    parser.add_argument("--gpg-key", help="Full fingerprint of the release signing key")
    parser.add_argument(
        "--gpg-homedir",
        type=Path,
        default=Path(os.environ.get("GNUPGHOME", Path.home() / ".gnupg")),
    )
    parser.add_argument("--repo-url", help="HTTPS URL of the published Flatpak repository")
    parser.add_argument(
        "--expected-tag", help="Require this release tag to match the source version"
    )
    parser.add_argument("--migration-bundle", type=Path, help="Official Flatpak 1.0.3 bundle")
    args = parser.parse_args()
    release_version = version()
    if args.expected_tag and args.expected_tag != "v" + release_version:
        parser.error("Release tag does not match the source version")
    if bool(args.gpg_key) != bool(args.repo_url):
        parser.error("Publishing requires both --gpg-key and --repo-url")
    signing = signing_options(args.gpg_key, args.gpg_homedir) if args.gpg_key else []
    if args.repo_url:
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from publish_flatpak import validate_url

        validate_url(args.repo_url)
    if signing and args.migration_bundle is None:
        parser.error("Signed publication requires --migration-bundle for previous installations")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = ROOT / "packaging" / f"{APP_ID}.json"
    if signing:
        public_key = output / "multipak.gpg"
        public_key.write_bytes(
            subprocess.check_output(
                ["gpg", "--homedir", str(args.gpg_homedir), "--batch", "--export", args.gpg_key]
            )
        )
        if not public_key.stat().st_size:
            raise ValueError("The signing public key could not be exported")
        (ROOT / "src/multipak/assets/update-signing.gpg").write_bytes(public_key.read_bytes())
    if args.local_source:
        source_archive = output / "multipak-source.tar.gz"
        archive_local_source(ROOT, source_archive)
        content = json.loads(manifest.read_text())
        module = next(item for item in content["modules"] if item["name"] == "multipak")
        module["sources"] = [local_source(source_archive)]
        manifest = output / f"{APP_ID}.local.json"
        manifest.write_text(json.dumps(content, indent=2) + "\n")
    if executable := shutil.which("flatpak-builder"):
        builder = [executable]
    else:
        builder = ["flatpak", "run", "--no-documents-portal", "org.flatpak.Builder"]
    subprocess.run(
        [
            *builder,
            "--user",
            "--force-clean",
            "--disable-rofiles-fuse",
            # The exact sources of every bundled component, as the GPL asks for
            # RPM and squashfs-tools: an APP_ID.Sources runtime in the same repo.
            "--bundle-sources",
            *signing,
            f"--state-dir={output / 'state'}",
            f"--repo={output / 'repo'}",
            str(output / "build"),
            str(manifest),
        ],
        cwd=ROOT,
        check=True,
    )
    architecture = subprocess.check_output(["flatpak", "--default-arch"], text=True).strip()
    if args.local_source:
        verify_local_sources(output / "repo", source_archive, architecture)
    bundle = output / f"multipak-{release_version}-{architecture}.flatpak"
    publication = []
    if args.migration_bundle:
        add_previous_id(output / "repo", args.migration_bundle, signing)
    if signing:
        subprocess.run(
            [
                "flatpak",
                "build-update-repo",
                *signing,
                "--generate-static-deltas",
                "--title=MultiPak",
                str(output / "repo"),
            ],
            check=True,
        )
        publication = [f"--repo-url={args.repo_url}", f"--gpg-keys={public_key}"]
    subprocess.run(
        [
            "flatpak",
            "build-bundle",
            *publication,
            str(output / "repo"),
            str(bundle),
            APP_ID,
            "stable",
            "--runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo",
        ],
        check=True,
    )
    sources = output / f"multipak-{release_version}-sources.flatpak"
    subprocess.run(
        [
            "flatpak",
            "build-bundle",
            "--runtime",
            str(output / "repo"),
            str(sources),
            f"{APP_ID}.Sources",
            "stable",
        ],
        check=True,
    )
    for path in (bundle, sources):
        path.with_suffix(".flatpak.sha256").write_text(
            hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name + "\n"
        )
    print(f"Created {bundle}")
    print(f"Created {sources} (publish it with the bundle)")


if __name__ == "__main__":
    main()
