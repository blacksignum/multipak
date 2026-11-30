#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Check the release signing key, and a published site, against the key 1.0.x releases trust.

"key" runs before signing; "site" runs after Pages deploys, before the personal site changes."""

import argparse
import json
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

# The key 1.0.x releases trust for their repository, redirect and update policy.
RELEASE_KEY = "E623574DC5215F33ED31E214D6787DA814DDE62B"
APP_ID = "io.github.blacksignum.multipak"
MAX_DOWNLOAD = 1024 * 1024


def fingerprints(public_key):
    """The fingerprints of every key in an exported public key, without importing it."""
    with tempfile.TemporaryDirectory(prefix="multipak-release-key-") as home:
        listed = subprocess.run(
            [
                "gpg",
                "--homedir",
                home,
                "--batch",
                "--with-colons",
                "--import-options",
                "show-only",
                "--import",
            ],
            input=public_key,
            capture_output=True,
            check=False,
            timeout=30,
        )
    found = [
        line.split(":")[9]
        for line in listed.stdout.decode("utf-8", "replace").splitlines()
        if line.startswith("fpr:")
    ]
    if listed.returncode or not found:
        raise ValueError("The public key could not be read")
    return found


def download(url, attempts=1, wait=0):
    """Fetch a small file, retrying while a fresh Pages deployment propagates."""
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                data = response.read(MAX_DOWNLOAD + 1)
            break
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts:
                raise
            time.sleep(wait)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError(f"{url} exceeds its size limit")
    return data


def check_key(public_key, published=None, expected=RELEASE_KEY):
    """The signing key must be the one 1.0.x trusts, and match the key published for it."""
    if fingerprints(public_key)[0] != expected:
        raise ValueError(f"The signing key is not the release key {expected}")
    if published is not None and fingerprints(published)[0] != expected:
        raise ValueError("The key published for previous releases is not the release key")


def check_site(base, public_key, version, attempts=1, wait=0, expected=RELEASE_KEY):
    """The deployed repository and update policy are reachable and signed by the release key."""
    check_key(public_key, expected=expected)
    base = base.rstrip("/") + "/"
    with tempfile.TemporaryDirectory(prefix="multipak-site-check-") as directory:
        temporary = Path(directory)
        keyring = temporary / "release.gpg"
        keyring.write_bytes(public_key)
        policy, signature = (
            download(base + "blacksignum/update-policy.json" + suffix, attempts, wait)
            for suffix in ("", ".asc")
        )
        (temporary / "policy.json").write_bytes(policy)
        (temporary / "policy.json.asc").write_bytes(signature)
        subprocess.run(
            [
                "gpgv",
                "--homedir",
                directory,
                "--keyring",
                str(keyring),
                str(temporary / "policy.json.asc"),
                str(temporary / "policy.json"),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        value = json.loads(policy)
        if value.get("app_id") != APP_ID or value.get("latest_version") != version:
            raise ValueError("The published update policy does not announce this release")
        repository = temporary / "repo"
        commands = [
            ["ostree", f"--repo={repository}", "init", "--mode=bare-user"],
            [
                "ostree",
                f"--repo={repository}",
                "remote",
                "add",
                "--set=gpg-verify=true",
                "--set=gpg-verify-summary=true",
                f"--gpg-import={keyring}",
                "release",
                base + "repo/",
            ],
            ["ostree", f"--repo={repository}", "remote", "refs", "release"],
        ]
        for command in commands:
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if result.returncode:
                raise ValueError(f"The published repository failed: {result.stderr.strip()}")
        if f"release:app/{APP_ID}/x86_64/stable" not in result.stdout.split():
            raise ValueError("The published repository does not contain MultiPak")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    key = commands.add_parser("key", help="Check the exported signing key before publication")
    key.add_argument("--public-key", type=Path, required=True)
    key.add_argument("--published-key-url", help="The key the previous releases were given")
    site = commands.add_parser("site", help="Check the deployed Pages site")
    site.add_argument("--url", required=True)
    site.add_argument("--public-key", type=Path, required=True)
    site.add_argument("--version", required=True)
    site.add_argument("--attempts", type=int, default=20)
    site.add_argument("--wait", type=float, default=30)
    args = parser.parse_args()
    public_key = args.public_key.read_bytes()
    if args.command == "key":
        published = download(args.published_key_url) if args.published_key_url else None
        check_key(public_key, published)
        print(f"Release key {RELEASE_KEY} verified.")
    else:
        check_site(args.url, public_key, args.version, args.attempts, args.wait)
        print(f"{args.url} serves MultiPak {args.version}, signed by the release key.")


if __name__ == "__main__":
    main()
