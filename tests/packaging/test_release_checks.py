# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


publication = load("publication_checks", "scripts/publish_flatpak.py")
builder = load("flatpak_builder_checks", "scripts/build_flatpak.py")
controller_builder = load("controller_builder_checks", "scripts/build_android_controller.py")
controller_check = load("controller_checks", "checks/release/verify_android_controller.py")
smoke = load("flatpak_smoke_checks", "checks/release/verify_flatpak.py")
migration = load("migration_checks", "checks/release/verify_flatpak_migration.py")
release_key = load("release_key_checks", "checks/release/verify_release_key.py")


@pytest.fixture(scope="module")
def signed_repository(tmp_path_factory, keys):
    if not all(shutil.which(tool) for tool in ("flatpak", "ostree")):
        pytest.skip("Flatpak and OSTree are required for real repository verification")
    root = tmp_path_factory.mktemp("repository")
    home = root / "gpg"
    home.mkdir(mode=0o700)
    subprocess.run(
        ["gpg", "--homedir", str(home), "--batch", "--import"],
        input=keys[1],
        check=True,
        capture_output=True,
    )
    listed = subprocess.check_output(
        ["gpg", "--homedir", str(home), "--with-colons", "--list-secret-keys"],
        text=True,
    )
    fingerprint = next(
        line.split(":")[9] for line in listed.splitlines() if line.startswith("fpr:")
    )
    tree = root / "build"
    (tree / "files/bin").mkdir(parents=True)
    (tree / "files/bin/fixture").write_text("#!/bin/sh\nexit 0\n")
    (tree / "files/bin/fixture").chmod(0o755)
    (tree / "metadata").write_text(
        f"[Application]\nname={publication.APP_ID}\n"
        "runtime=org.kde.Platform/x86_64/6.11\nsdk=org.kde.Sdk/x86_64/6.11\ncommand=fixture\n"
    )
    subprocess.run(["flatpak", "build-finish", str(tree)], check=True, capture_output=True)
    repo = root / "repo"
    subprocess.run(["ostree", f"--repo={repo}", "init", "--mode=archive-z2"], check=True)
    signing = [f"--gpg-sign={fingerprint}", f"--gpg-homedir={home}"]
    subprocess.run(
        ["flatpak", "build-export", *signing, str(repo), str(tree), "stable"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["flatpak", "build-update-repo", *signing, "--no-update-appstream", str(repo)],
        check=True,
        capture_output=True,
    )
    public = root / "public.gpg"
    public.write_bytes(keys[0])
    yield repo, home, fingerprint, public
    subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"], check=False)


def test_real_signed_repository_is_accepted(tmp_path, signed_repository):
    repo, _, _, public = signed_repository
    output = tmp_path / "pages"
    publication.prepare(repo, output, "https://example.org/repo/", public.read_bytes(), "1.1.0")
    assert (output / "repo/summary").read_bytes() == (repo / "summary").read_bytes()


@pytest.mark.parametrize("damaged", ["summary", "summary.sig", "summary.idx"])
def test_invalid_repository_metadata_is_rejected_before_publication(
    tmp_path,
    signed_repository,
    damaged,
):
    repo, _, _, public = signed_repository
    broken = tmp_path / "repo"
    shutil.copytree(repo, broken)
    (broken / damaged).write_bytes(b"not signed Flatpak metadata")
    output = tmp_path / "pages"
    with pytest.raises(ValueError, match="Invalid signed Flatpak"):
        publication.prepare(
            broken, output, "https://example.org/repo/", public.read_bytes(), "1.1.0"
        )
    assert not output.exists()


def test_corrupt_repository_content_is_rejected(tmp_path, signed_repository):
    repo, _, _, public = signed_repository
    broken = tmp_path / "repo"
    shutil.copytree(repo, broken)
    content = next((broken / "objects").rglob("*.filez"))
    content.write_bytes(b"broken content")
    with pytest.raises(ValueError, match="Invalid signed Flatpak"):
        publication.prepare(
            broken, tmp_path / "pages", "https://example.org/repo/", public.read_bytes(), "1.1.0"
        )
    assert not (tmp_path / "pages").exists()


def test_only_the_key_previous_releases_trust_may_sign(keys):
    public, fingerprint = keys[0], release_key.fingerprints(keys[0])[0]
    release_key.check_key(public, public, expected=fingerprint)
    with pytest.raises(ValueError, match="not the release key"):
        release_key.check_key(public, expected="0" * 40)
    with pytest.raises(ValueError):
        release_key.check_key(public, b"not a key", expected=fingerprint)


def test_the_published_site_is_checked_before_the_personal_site_changes(
    tmp_path, signed_repository
):
    repo, home, fingerprint, public = signed_repository
    output = tmp_path / "pages"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/publish_flatpak.py"),
            "--repository",
            str(repo),
            "--output",
            str(output),
            "--repo-url",
            "https://example.org/repo/",
            "--public-key",
            str(public),
            "--version",
            "1.1.0",
            "--gpg-key",
            fingerprint,
            "--gpg-homedir",
            str(home),
        ],
        check=True,
        capture_output=True,
    )
    key = public.read_bytes()
    release_key.check_site(output.as_uri(), key, "1.1.0", expected=fingerprint)
    with pytest.raises(ValueError, match="does not announce"):
        release_key.check_site(output.as_uri(), key, "1.1.1", expected=fingerprint)
    with pytest.raises(ValueError, match="not the release key"):
        release_key.check_site(output.as_uri(), key, "1.1.0")


def test_publication_writes_compatible_policies_and_signed_redirect(tmp_path, signed_repository):
    repo, home, fingerprint, public = signed_repository
    output = tmp_path / "pages"
    legacy = tmp_path / "legacy"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/publish_flatpak.py"),
            "--repository",
            str(repo),
            "--output",
            str(output),
            "--legacy-output",
            str(legacy),
            "--repo-url",
            "https://example.org/repo/",
            "--public-key",
            str(public),
            "--version",
            "1.1.0",
            "--gpg-key",
            fingerprint,
            "--gpg-homedir",
            str(home),
        ],
        check=True,
        capture_output=True,
    )
    for path, app_id in [
        (output / "blacksignum", publication.APP_ID),
        (legacy / "multipak", builder.PREVIOUS_APP_ID),
    ]:
        policy = path / "update-policy.json"
        assert json.loads(policy.read_text())["app_id"] == app_id
        subprocess.run(
            [
                "gpgv",
                "--homedir",
                str(home),
                "--keyring",
                str(public),
                str(policy) + ".asc",
                str(policy),
            ],
            check=True,
            capture_output=True,
        )
    publication.verify_repository(legacy / "multipak/repo", public.read_bytes())
    # Every link on the personal site's root page resolves under that root.
    root_links = re.findall(r'href="([^"]+)"', (legacy / "index.html").read_text())
    assert root_links == ["multipak/"]
    assert all(
        (legacy / "multipak" / link).is_file()
        for link in re.findall(r'href="([^":]+)"', (legacy / "multipak/index.html").read_text())
    )
    summary = subprocess.check_output(
        ["ostree", f"--repo={legacy}/multipak/repo", "summary", "--view"],
        text=True,
    )
    assert "https://example.org/repo/" in summary


def test_a_changed_working_tree_is_never_served_from_the_build_cache(tmp_path):
    # flatpak-builder keys its cache on the module's sources: the checksum must follow
    # the archive, or a rebuild would silently reuse the previous application.
    archive = tmp_path / "multipak-source.tar.gz"
    archive.write_bytes(b"first")
    first = builder.local_source(archive)
    archive.write_bytes(b"second")
    second = builder.local_source(archive)
    assert first["type"] == "archive" and first["path"] == "multipak-source.tar.gz"
    assert first["sha256"] != second["sha256"]
    assert second["sha256"] == hashlib.sha256(b"second").hexdigest()


def test_source_archive_includes_the_exact_local_application(tmp_path):
    archive = tmp_path / "source.tar.gz"
    builder.archive_local_source(ROOT, archive)
    first = archive.read_bytes()
    builder.archive_local_source(ROOT, archive)
    assert archive.read_bytes() == first
    with tarfile.open(archive) as source:
        for name in (
            "src/multipak/__init__.py",
            "scripts/build_flatpak.py",
            "android/controller/AndroidManifest.xml",
            "LICENSE",
            "NOTICE",
        ):
            assert source.extractfile("multipak/" + name).read() == (ROOT / name).read_bytes()
        assert not any("/.git/" in item.name or "/__pycache__/" in item.name for item in source)


def test_modified_baseline_is_rejected_before_running_flatpak(tmp_path, monkeypatch):
    bundle = tmp_path / "multipak-1.0.3-x86_64.flatpak"
    bundle.write_bytes(b"modified release")
    monkeypatch.setattr(
        migration.subprocess,
        "check_output",
        lambda *_args, **_kwargs: pytest.fail("unverified baseline was executed"),
    )
    with pytest.raises(ValueError, match="unmodified official"):
        migration.verify(tmp_path / "repo", tmp_path / "key", bundle, "1.1.0")


@pytest.fixture
def controller(tmp_path, monkeypatch):
    source = tmp_path / "source"
    shutil.copytree(ROOT / "android/controller", source)
    apk = tmp_path / "controller.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("assets/multipak-source.sha256", controller_builder.source_digest(source))
        archive.writestr("classes.dex", b"dex\n035\0")
    monkeypatch.setattr(controller_check.subprocess, "run", lambda *_a, **_k: None)
    monkeypatch.setattr(
        controller_check.subprocess,
        "check_output",
        lambda *_a, **_k: (
            "package: name='io.github.blacksignum.multipak.controller' "
            "versionCode='9' versionName='1.0'"
        ),
    )
    return source, apk


def test_apk_with_current_sources_is_accepted(tmp_path, controller):
    source, apk = controller
    assert controller_check.verify(apk, source, tmp_path, tmp_path)["version"] == "1.0"


def test_stale_controller_apk_is_rejected(tmp_path, controller):
    source, apk = controller
    java = next(source.rglob("*.java"))
    java.write_text(java.read_text() + "\n// changed source\n")
    with pytest.raises(ValueError, match="sources changed"):
        controller_check.verify(apk, source, tmp_path, tmp_path)


def test_wrong_controller_apk_identity_is_rejected(tmp_path, controller, monkeypatch):
    source, apk = controller
    monkeypatch.setattr(
        controller_check.subprocess,
        "check_output",
        lambda *_a, **_k: "package: name='wrong.app' versionCode='9' versionName='1.0'",
    )
    with pytest.raises(ValueError, match="identity or version"):
        controller_check.verify(apk, source, tmp_path, tmp_path)


def test_smoke_rejects_wrong_installed_version_and_removes_old_report(tmp_path, monkeypatch):
    monkeypatch.setattr(smoke.Path, "home", lambda: tmp_path)
    output = tmp_path / "output"
    output.mkdir()
    report = output / "flatpak-smoke.json"
    report.write_text('{"version":"1.1.0","manager_window":true}')
    monkeypatch.setattr(
        sys, "argv", ["verify", "--output", str(output), "--expected-version", "1.1.0"]
    )
    monkeypatch.setattr(
        smoke,
        "run",
        lambda command, **_k: (
            json.dumps({"version": "1.0.3", "app_id": smoke.APP_ID}) if "-c" in command else ""
        ),
    )
    with pytest.raises(RuntimeError, match="expected release"):
        smoke.main()
    assert not report.exists()


def test_smoke_cannot_report_success_for_invalid_screenshots(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtGui")
    monkeypatch.setattr(smoke.Path, "home", lambda: tmp_path)
    output = tmp_path / "output"
    monkeypatch.setattr(
        sys, "argv", ["verify", "--output", str(output), "--expected-version", "1.1.0"]
    )
    monkeypatch.setattr(smoke, "appimage_fixture", lambda directory, version: directory / version)

    def run(command, **kwargs):
        if smoke.INSPECT in command:
            return json.dumps({"version": "1.1.0", "app_id": smoke.APP_ID})
        if "--screenshot" in command:
            Path(command[-1]).write_bytes(b"not a PNG" * 100)
        if smoke.VERIFY_IMAGE in command:
            return subprocess.check_output(
                [sys.executable, "-c", smoke.VERIFY_IMAGE, command[-1]],
                text=True,
            )
        return "{}"

    monkeypatch.setattr(smoke, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        smoke.main()
    assert not (output / "flatpak-smoke.json").exists()


def test_failed_policy_signing_leaves_no_partial_publication(tmp_path, signed_repository):
    repo, home, fingerprint, public = signed_repository
    empty_home = tmp_path / "empty-signing"
    empty_home.mkdir(mode=0o700)
    output = tmp_path / "pages"
    legacy = tmp_path / "legacy"
    command = [
        sys.executable,
        str(ROOT / "scripts/publish_flatpak.py"),
        "--repository",
        str(repo),
        "--output",
        str(output),
        "--legacy-output",
        str(legacy),
        "--repo-url",
        "https://example.org/repo/",
        "--public-key",
        str(public),
        "--version",
        "1.1.0",
        "--gpg-key",
        fingerprint,
        "--gpg-homedir",
    ]
    result = subprocess.run(command + [str(empty_home)], capture_output=True, check=False)
    assert result.returncode != 0
    assert not output.exists()
    assert not legacy.exists()
    subprocess.run(command + [str(home)], capture_output=True, check=True)
    assert (output / "update-policy.json.asc").is_file()
    assert (legacy / "multipak/repo/summary.sig").is_file()


def test_bundled_controller_apk_matches_the_current_sources():
    with zipfile.ZipFile(ROOT / "third_party/waydroid/assets/multipak-controller.apk") as apk:
        recorded = apk.read("assets/multipak-source.sha256").decode().strip()
    assert recorded == controller_builder.source_digest(ROOT / "android/controller")


@pytest.mark.parametrize("archived", [None, b"different archive", b"expected archive"])
def test_exported_sources_cannot_omit_or_replace_the_application(tmp_path, monkeypatch, archived):
    source = tmp_path / "multipak-source.tar.gz"
    source.write_bytes(b"expected archive")

    def output(command, **kwargs):
        if "ls" in command:
            return (
                ""
                if archived is None
                else "-00644 0 0 16 /files/downloads/hash/multipak-source.tar.gz"
            )
        return archived

    monkeypatch.setattr(builder.subprocess, "check_output", output)
    if archived == b"expected archive":
        builder.verify_local_sources(tmp_path / "repo", source, "x86_64")
    else:
        with pytest.raises(RuntimeError, match="Sources runtime"):
            builder.verify_local_sources(tmp_path / "repo", source, "x86_64")


def test_failed_apk_signing_preserves_the_previous_output(tmp_path, monkeypatch):
    output = tmp_path / "controller.apk"
    output.write_bytes(b"previous signed APK")
    monkeypatch.setenv("MULTIPAK_KEYSTORE_PASSWORD", "disposable-fixture")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build",
            "--java-home",
            str(tmp_path),
            "--build-tools",
            str(tmp_path),
            "--android-jar",
            str(tmp_path / "android.jar"),
            "--keystore",
            str(tmp_path / "fixture.p12"),
            "--output",
            str(output),
        ],
    )

    def run(command, **kwargs):
        if command[0].endswith("aapt2") and "link" in command:
            with zipfile.ZipFile(command[command.index("-o") + 1], "w"):
                pass
        if command[0].endswith("d8"):
            (Path(command[command.index("--output") + 1]) / "classes.dex").write_bytes(b"dex\n")
        if command[0].endswith("apksigner"):
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(controller_builder.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        controller_builder.main()
    assert output.read_bytes() == b"previous signed APK"
