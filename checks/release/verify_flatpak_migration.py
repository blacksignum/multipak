#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Exercise previous official bundles against a signed repository in disposable installations."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

APP_ID = "io.github.blacksignum.multipak"
PREVIOUS_ID = "io.github.goulielmos_linux.multipak"
BASELINES = {
    "multipak-1.0.2-x86_64.flatpak": (
        "08c01701fd3a94786173fc64c850f59f7d978b1b49bcac525f5ec1f6c295aba2"
    ),
    "multipak-1.0.3-x86_64.flatpak": (
        "51924aefb275cce602d245aab46ca6805e8e8802493aff659b250995b2d1a5bc"
    ),
}
PROBE = """
import json, os, sys
from pathlib import Path
from multipak import __version__, host
assert __version__ == sys.argv[1], (__version__, sys.argv[1])
assert host.APP_ID == sys.argv[2], host.APP_ID
for key in ('XDG_CONFIG_HOME', 'XDG_DATA_HOME'):
    assert Path(os.environ[key], 'migration-marker').read_text() == sys.argv[3]
print(json.dumps({'version': __version__, 'app_id': host.APP_ID, 'data_preserved': True}))
"""


def verify(repository, public_key, bundle, expected_version):
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != BASELINES.get(bundle.name):
        raise ValueError("Use an unmodified official Flatpak 1.0.2 or 1.0.3 baseline bundle")
    with tempfile.TemporaryDirectory(prefix="multipak-migration-") as directory:
        root = Path(directory)
        home = root / "home"
        home.mkdir()
        installation = root / "flatpak"
        environment = dict(
            os.environ,
            HOME=str(home),
            FLATPAK_USER_DIR=str(installation),
            XDG_DATA_HOME=str(home / ".local/share"),
            XDG_CONFIG_HOME=str(home / ".config"),
            XDG_CACHE_HOME=str(home / ".cache"),
        )

        def flatpak(*arguments):
            return subprocess.check_output(
                ["flatpak", *map(str, arguments)], env=environment, text=True, timeout=300
            )

        # Fail before any mutation if a wrapper discarded the isolation environment.
        installed = flatpak("list", "--user", "--columns=application")
        if installed.strip() or not (installation / "repo/config").is_file():
            raise RuntimeError("Flatpak is not using the disposable installation")
        flatpak("install", "--user", "--noninteractive", "--no-deps", "--bundle", bundle)
        old_ref = flatpak("info", "--user", "--show-ref", PREVIOUS_ID).strip()
        if not old_ref.startswith("app/" + PREVIOUS_ID + "/"):
            raise RuntimeError("The baseline bundle does not contain the previous application ID")
        origin = flatpak("info", "--user", "--show-origin", PREVIOUS_ID).strip()
        marker = bundle.name
        for name in ("config", "data"):
            target = home / ".var/app" / PREVIOUS_ID / name
            target.mkdir(parents=True, exist_ok=True)
            (target / "migration-marker").write_text(marker)
        flatpak(
            "remote-modify",
            "--user",
            f"--gpg-import={public_key}",
            f"--url={repository.as_uri()}",
            origin,
        )
        flatpak("update", "--user", "--noninteractive", "--no-deps")
        installed = flatpak("list", "--user", "--columns=application").splitlines()
        if APP_ID not in installed or PREVIOUS_ID in installed:
            raise RuntimeError("The update did not replace the previous application ID")
        runtime = flatpak("info", "--user", "--show-runtime", APP_ID).strip()
        runtime_files = Path(
            subprocess.check_output(
                ["flatpak", "info", "--show-location", runtime],
                text=True,
                timeout=30,
            ).strip()
        )
        # Reuse the already installed runtime read-only, without copying several GiB.
        runtime_link = installation / "runtime" / runtime
        runtime_link.parent.mkdir(parents=True, exist_ok=True)
        runtime_link.symlink_to(runtime_files.parent.parent, target_is_directory=True)
        result = json.loads(
            flatpak(
                "run",
                "--no-documents-portal",
                "--user",
                "--command=python3",
                APP_ID,
                "-c",
                PROBE,
                expected_version,
                APP_ID,
                marker,
            )
        )
        result["previous_bundle"] = bundle.name
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--previous-bundle", required=True, action="append", type=Path)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.unlink(missing_ok=True)
    results = [
        verify(
            args.repository.resolve(),
            args.public_key.resolve(),
            bundle.resolve(),
            args.expected_version,
        )
        for bundle in args.previous_bundle
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
