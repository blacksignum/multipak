# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import pytest
from support.puppy import SPECS as SPECS
from support.puppy import _elf as _elf
from support.puppy import make_pet as make_pet

from multipak import metadata
from multipak.packages import puppy


@pytest.mark.parametrize("compression", ["gzip", "xz"])
@pytest.mark.parametrize("filename", ["demo-app-2.1.pet", "renamed.bin"])
def test_reads_pet_package(tmp_path, monkeypatch, compression, filename):
    monkeypatch.setattr(metadata.platform, "machine", lambda: "x86_64")
    path = make_pet(tmp_path / filename, compression=compression)
    assert metadata.package_kind(path) == "puppy"
    package = metadata.inspect_package(path, None)
    assert (package.kind, package.name, package.version, package.architecture) == (
        "puppy",
        "demo-app",
        "2.1-3",
        "x86_64",
    )
    assert puppy.read_info(path) == puppy.Info(
        "demo-app",
        "2.1",
        "3",
        "x86_64",
        "Demo application",
        "+library\n+tool",
        "debian",
        "bookworm",
    )
    assert package.dependencies == "+library\n+tool"
    assert (package.distro_hint, package.distro_hint_source) == ("debian-12", "metadata")
    assert list(tmp_path.iterdir()) == [path]


def test_recognizes_legacy_pets_without_specs(tmp_path):
    path = make_pet(
        tmp_path / "renamed.pet",
        members=[("old-tool-1.2-noarch/usr/bin/tool", b"#!/bin/sh\nexit 77\n")],
    )
    package = metadata.inspect_package(path, None)
    assert (package.name, package.version, package.architecture) == (
        "old-tool",
        "1.2",
        "noarch",
    )


def test_keeps_missing_version_and_architecture_unspecified(tmp_path):
    specs = b"puppy-config|puppy-config|||Utility|24K||puppy-config.pet||Configuration|||\n"
    path = make_pet(tmp_path / "config.pet", members=[("puppy-config/pet.specs", specs)])
    package = metadata.inspect_package(path, None)
    # Without programs, the package is architecture independent.
    assert (package.name, package.version, package.architecture) == (
        "puppy-config",
        "",
        "noarch",
    )
    assert (package.distro_hint, package.distro_hint_source) == ("debian-12", "default")


def test_reads_legacy_named_specs(tmp_path):
    path = make_pet(
        tmp_path / "demo.pet",
        members=[("demo-app-2.1/demo-app-2.1.pet.specs", SPECS)],
    )
    assert puppy.read_info(path).name == "demo-app"


def test_has_no_assumed_architecture_when_elf_headers_disagree(tmp_path):
    path = make_pet(
        tmp_path / "mixed.pet",
        members=[
            ("demo-app-2.1/pet.specs", SPECS),
            ("demo-app-2.1/usr/bin/demo", _elf(62)),
            ("demo-app-2.1/usr/bin/demo-arm", _elf(183)),
        ],
    )
    assert puppy.read_info(path).architecture == ""


def test_rejects_incompatible_elf_architecture(tmp_path, monkeypatch):
    path = make_pet(tmp_path / "demo.pet")
    monkeypatch.setattr(metadata.platform, "machine", lambda: "aarch64")
    with pytest.raises(ValueError, match="Architecture x86_64 is incompatible with aarch64"):
        metadata.inspect_package(path, None)


def test_rejects_a_normal_tarball_with_pet_extension(tmp_path):
    path = make_pet(tmp_path / "demo.pet", with_checksum=False)
    with pytest.raises(ValueError, match="PET checksum trailer"):
        metadata.package_kind(path)


def test_rejects_mismatched_checksum(tmp_path):
    path = make_pet(tmp_path / "demo.pet")
    path.write_bytes(path.read_bytes()[:-32] + b"0" * 32)
    with pytest.raises(ValueError, match="PET checksum does not match"):
        metadata.package_kind(path)


@pytest.mark.parametrize(
    "members,message",
    [
        ([("../pet.specs", SPECS)], "Invalid Puppy Linux package directory"),
        ([("demo-app-2.1/pet.specs", "/a/link")], "pet.specs metadata"),
        (
            [("demo-app-2.1/pet.specs", SPECS), ("demo-app-2.1/pet.specs", SPECS)],
            "duplicate Puppy Linux pet.specs",
        ),
        ([("demo-app-2.1/pet.specs", b"not a record")], "pet.specs metadata"),
    ],
)
def test_rejects_invalid_pet_metadata(tmp_path, members, message):
    path = make_pet(tmp_path / "demo.pet", members=members)
    with pytest.raises(ValueError, match=message):
        metadata.inspect_package(path, None)


def test_limits_metadata_decompression(tmp_path, monkeypatch):
    path = make_pet(
        tmp_path / "demo.pet",
        members=[
            ("demo-app-2.1/usr/share/data", b"x" * 32_768),
            ("demo-app-2.1/pet.specs", SPECS),
        ],
    )
    monkeypatch.setattr(puppy, "MAX_ARCHIVE_SCAN", 16_384)
    with pytest.raises(ValueError, match="metadata exceeds the read limit"):
        puppy.read_info(path)
