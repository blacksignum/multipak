# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import io
import json
from types import SimpleNamespace

import pytest
from support.snap import Opener as Opener
from support.snap import store_reply as store_reply

from multipak.snap import store as snap_store


@pytest.mark.parametrize(
    "text,name",
    [
        ("hello-world", "hello-world"),
        ("snap:hello-world", "hello-world"),
        # The Snap Store website's "View in Desktop store" button opens snap://NAME.
        ("snap://mindustry", "mindustry"),
        ("snap://mindustry/", "mindustry"),
        ("snap://mindustry?channel=latest/stable", "mindustry"),
        ("https://snapcraft.io/hello-world", "hello-world"),
        ("https://snapcraft.io/install/hello-world/fedora", ""),
        ("https://snapcraft.io/hello-world?x=1", "hello-world"),
        ("../etc", ""),
        ("Hello", ""),
    ],
)
def test_store_names_and_links(text, name):
    assert snap_store.store_name(text) == name


def test_store_release_and_verified_download(tmp_path):
    payload = b"hsqs" + b"x" * 100
    opener = Opener(
        {
            snap_store.API + "hello": store_reply(payload),
            "https://api.snapcraft.io/download/hello_42.snap": payload,
        }
    )
    release = snap_store.release("hello", opener=opener, arch="amd64")
    assert (release.revision, release.base, release.size) == ("42", "core22", 104)
    assert opener.requests[0].get_header("Snap-device-series") == "16"
    target = snap_store.download(release, tmp_path / "hello.snap", opener=opener)
    assert target.read_bytes() == payload


def test_a_download_that_does_not_match_the_digest_is_discarded(tmp_path):
    opener = Opener(
        {
            snap_store.API + "hello": store_reply(b"good"),
            "https://api.snapcraft.io/download/hello_42.snap": b"evil",
        }
    )
    release = snap_store.release("hello", opener=opener, arch="amd64")
    with pytest.raises(RuntimeError, match="verification"):
        snap_store.download(release, tmp_path / "hello.snap", opener=opener)
    assert list(tmp_path.iterdir()) == []


def test_insecure_download_addresses_are_refused():
    opener = Opener({snap_store.API + "hello": store_reply(b"x", url="http://example.org/x")})
    with pytest.raises(RuntimeError):
        snap_store.release("hello", opener=opener, arch="amd64")


@pytest.mark.parametrize(
    "argument,channel",
    [
        ("snap://firefox", ""),
        ("snap://firefox?channel=latest/edge", "latest/edge"),
        ("snap://firefox?channel=beta", "latest/beta"),
        ("snap://firefox?channel=esr/stable", "esr/stable"),
        ("https://snapcraft.io/firefox?channel=latest/candidate", "latest/candidate"),
        # A branch, or anything else, is not followed: the stable release is used.
        ("snap://firefox?channel=latest/edge/fix-1", ""),
        ("snap://firefox?channel=nightly", ""),
    ],
)
def test_the_channel_of_a_store_link_is_followed(argument, channel):
    pytest.importorskip("PySide6")
    from multipak.kirigami.live import installer_target

    target = installer_target(argument)
    assert target == "firefox" and target.channel == channel


def test_a_closed_risk_follows_the_next_more_stable_one():
    import json as json_module

    def entry(track, risk, revision):
        return {
            "channel": {"architecture": "amd64", "track": track, "risk": risk},
            "revision": revision,
            "version": str(revision),
            "download": {"url": "https://x/f.snap", "sha3-384": "a" * 96, "size": 1},
        }

    data = {
        "channel-map": [
            entry("latest", "stable", 10),
            entry("latest", "beta", 12),
            entry("esr", "stable", 5),
        ]
    }

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    fake = SimpleNamespace(open=lambda request, timeout=30: Reply(json_module.dumps(data).encode()))
    release = snap_store.release("firefox", opener=fake, arch="amd64")
    assert (release.revision, release.channel) == ("10", "latest/stable")
    # Every published channel, to choose from: latest first, the most stable first.
    assert release.channels == (
        ("latest/stable", "10"),
        ("latest/beta", "12"),
        ("esr/stable", "5"),
    )
    # edge is closed: it follows beta, as with snapd; the channel stays latest/edge.
    release = snap_store.release("firefox", opener=fake, arch="amd64", channel="latest/edge")
    assert (release.revision, release.channel) == ("12", "latest/edge")
    release = snap_store.release("firefox", opener=fake, arch="amd64", channel="esr/stable")
    assert release.revision == "5"
    with pytest.raises(ValueError, match="channel 2.0/stable"):
        snap_store.release("firefox", opener=fake, arch="amd64", channel="2.0/stable")


def test_the_store_lists_the_components_of_a_revision():
    reply = {
        "channel-map": [
            {
                "channel": {"architecture": "amd64", "risk": "stable", "track": "latest"},
                "revision": 5,
                "version": "2",
                "download": {
                    "url": "https://api.snapcraft.io/x.snap",
                    "sha3-384": "a" * 96,
                    "size": 10,
                },
                "resources": [
                    {
                        "name": "extra",
                        "type": "component/standard",
                        "revision": 3,
                        "version": "1",
                        "download": {
                            "url": "https://api.snapcraft.io/c",
                            "sha3-384": "b" * 96,
                            "size": 4,
                        },
                    },
                    {"name": "bad", "type": "component/standard", "download": {}},
                    "not a resource",
                ],
            }
        ]
    }
    opener = Opener({snap_store.API + "parts": json.dumps(reply).encode()})
    release = snap_store.release("parts", opener=opener, arch="amd64")
    (resource,) = release.resources
    assert (resource.name, resource.kind, resource.revision) == ("extra", "standard", "3")
