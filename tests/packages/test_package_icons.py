# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Read icons from real small archives, including unsafe and bounded inputs."""

import io
import tarfile
import threading
from pathlib import PurePosixPath

import pytest

from multipak.integration import package_icons as icons
from multipak.models import Package
from multipak.process import Cancelled

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>'


def package(tmp_path, entries):
    path = tmp_path / "demo.pkg.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        for name, value in entries.items():
            member = tarfile.TarInfo(name)
            if isinstance(value, tuple):
                member.type = tarfile.SYMTYPE
                member.linkname = value[0]
                archive.addfile(member)
            else:
                member.size = len(value)
                archive.addfile(member, io.BytesIO(value))
    return Package(path, "arch", "demo", "1", "any")


def desktop(icon, extra=""):
    return f"[Desktop Entry]\nType=Application\nName=Demo\nExec=demo\nIcon={icon}\n{extra}".encode()


def test_reads_the_declared_icon_without_extracting_files(tmp_path):
    pkg = package(
        tmp_path,
        {
            "usr/share/applications/demo.desktop": desktop("demo"),
            "usr/share/icons/hicolor/scalable/apps/demo.svg": SVG,
        },
    )
    assert icons.read_package_icon(pkg) == (SVG, ".svg")
    assert list(tmp_path.iterdir()) == [pkg.path]


def test_prefers_the_visible_main_launcher_and_a_scalable_hicolor_icon(tmp_path):
    fallback = b"<svg><title>fallback</title></svg>"
    pkg = package(
        tmp_path,
        {
            "usr/share/applications/helper.desktop": desktop("helper", "NoDisplay=true\n"),
            "usr/share/applications/demo.desktop": desktop("demo"),
            "usr/share/pixmaps/demo.svg": fallback,
            "usr/share/icons/hicolor/scalable/apps/demo.svg": SVG,
            "usr/share/icons/hicolor/scalable/apps/helper.svg": fallback,
        },
    )
    assert icons.read_package_icon(pkg) == (SVG, ".svg")


@pytest.mark.parametrize("name", ["/outside.svg", "../outside.svg", "usr/share/icons/link.svg"])
def test_does_not_follow_links_or_unsafe_archive_paths(tmp_path, name):
    pkg = package(
        tmp_path,
        {
            "usr/share/applications/demo.desktop": desktop("/" + name.lstrip("/")),
            name: ("/etc/passwd",),
        },
    )
    assert icons.read_package_icon(pkg) == (b"", "")


@pytest.mark.parametrize(
    "data",
    [
        b"not an image",
        b"<!DOCTYPE svg><svg/>",
        b'<svg><image href="https://example.org/icon.png"/></svg>',
        b'<svg><image href="file:///etc/passwd"/></svg>',
        b"<svg>\0</svg>",
    ],
)
def test_invalid_or_externally_referencing_svg_is_ignored(tmp_path, data):
    pkg = package(
        tmp_path,
        {
            "usr/share/applications/demo.desktop": desktop("demo"),
            "usr/share/pixmaps/demo.svg": data,
        },
    )
    assert icons.read_package_icon(pkg) == (b"", "")


def test_can_use_an_internal_svg_reference(tmp_path):
    data = b'<svg><defs><path id="shape"/></defs><use href="#shape"/></svg>'
    pkg = package(
        tmp_path,
        {
            "usr/share/applications/demo.desktop": desktop("demo"),
            "usr/share/pixmaps/demo.svg": data,
        },
    )
    assert icons.read_package_icon(pkg) == (data, ".svg")


@pytest.mark.parametrize("limit", ["MAX_ICON", "MAX_DESKTOP", "MAX_MEMBERS"])
def test_size_and_member_limits_discard_the_icon_without_failing_inspection(
    tmp_path, monkeypatch, limit
):
    pkg = package(
        tmp_path,
        {"usr/share/applications/demo.desktop": desktop("demo"), "usr/share/pixmaps/demo.svg": SVG},
    )
    monkeypatch.setattr(icons, limit, 0)
    assert icons.read_package_icon(pkg) == (b"", "")


def test_cancellation_is_propagated_instead_of_becoming_a_missing_icon(tmp_path):
    pkg = package(tmp_path, {"usr/share/applications/demo.desktop": desktop("demo")})
    event = threading.Event()
    event.set()
    with pytest.raises(Cancelled):
        icons.read_package_icon(pkg, event)


def test_timeout_or_corrupt_archive_does_not_block_package_information(tmp_path, monkeypatch):
    pkg = package(tmp_path, {"usr/share/applications/demo.desktop": desktop("demo")})
    monkeypatch.setattr(icons, "SCAN_SECONDS", -1)
    assert icons.read_package_icon(pkg) == (b"", "")
    pkg.path.write_bytes(b"damaged archive")
    assert icons.read_package_icon(pkg) == (b"", "")


@pytest.mark.parametrize(
    "width,height,valid",
    [(1, 1, True), (4096, 4096, True), (0, 1, False), (4097, 1, False), (1, 4097, False)],
)
def test_png_header_bounds_prevent_oversized_dimensions(width, height, valid):
    data = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + b"\0" * 9
    )
    assert icons._format(data, ".png") is valid


def test_icon_ranking_prefers_hicolor_svg_near_the_target_size():
    paths = [
        PurePosixPath(p)
        for p in [
            "usr/share/icons/hicolor/256x256/apps/demo.png",
            "usr/share/icons/hicolor/128x128/apps/demo.png",
            "usr/share/pixmaps/demo.svg",
            "usr/share/icons/hicolor/scalable/apps/demo.svg",
        ]
    ]
    ranked = sorted(paths, key=icons._icon_rank)
    assert ranked[0] == paths[-1]
    assert ranked.index(paths[1]) < ranked.index(paths[0])
