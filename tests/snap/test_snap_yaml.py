# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import pytest
from support.snap import FIREFOX as FIREFOX

from multipak.snap.yaml import YamlError, loads

GTK2_COMMON_THEMES = """name: gtk2-common-themes
version: '0.1'
summary: All the (common) GTK 2 engines
description: 'A snap that exports various GTK 2.x theme engines

'
architectures:
- amd64
confinement: strict
"""


def test_yaml_reader_matches_the_structure_snapcraft_writes():
    data = loads(FIREFOX)
    assert data["description"] == (
        "Firefox is a powerful, extensible web browser.\n\nSecond paragraph: with a colon."
    )
    assert data["apps"]["firefox"]["command-chain"] == ["snap/command-chain/desktop-launch"]
    assert data["apps"]["geckodriver"]["plugs"] == ["network", "network-bind"]
    assert data["apps"]["firefox"]["environment"]["GTK_USE_PORTAL"] == "1"
    assert data["layout"]["/usr/lib/x86_64-linux-gnu/webkit2gtk-4.0"] == {
        "bind": "$SNAP/gnome-platform/webkit"
    }


@pytest.mark.parametrize(
    "text",
    [
        "a: &x 1\nb: *x\n",  # Anchors and aliases are not part of snap.yaml.
        "a: 1\na: 2\n",
        "a:\n\t- tab\n",
        "a: 'unfinished\n",
        "a: !!python/object x\n",
    ],
)
def test_yaml_reader_rejects_what_it_does_not_understand(text):
    with pytest.raises(YamlError):
        loads(text)


def test_yaml_reader_agrees_with_pyyaml_on_generated_documents():
    yaml = pytest.importorskip("yaml")
    import random
    import string

    def normal(value):
        if value is None:
            return ""
        if isinstance(value, dict):
            return {str(k): normal(v) for k, v in value.items()}
        if isinstance(value, list):
            return [normal(v) for v in value]
        return str(value)

    alphabet = string.ascii_letters + string.digits + " _-./$:{}'\"#,[]|>\\"

    def value(depth=0):
        choice = random.random()
        if depth > 3 or choice < 0.4:
            return "".join(random.choice(alphabet) for _ in range(random.randint(1, 20)))
        if choice < 0.7:
            return {value(9).strip() or "k": value(depth + 1) for _ in range(random.randint(1, 4))}
        return [value(depth + 1) for _ in range(random.randint(1, 4))]

    random.seed(7)
    checked = 0
    for index in range(1500):
        text = yaml.dump({f"k{index}": value()}, default_flow_style=False, width=60)
        try:
            ours = loads(text)
        except YamlError:
            continue  # Refusing is safe; reading differently is not.
        assert normal(ours) == normal(yaml.load(text, Loader=yaml.BaseLoader)), text
        checked += 1
    assert checked > 1200


def test_yaml_reader_reads_long_values_wrapped_over_several_lines():
    # Older snapcraft wrote snap.yaml with PyYAML, which wraps long values at 80
    # columns, quoted or not (core20, among others).
    text = (
        "name: core20\n"
        'description: "The base snap based on the Ubuntu 20.04 release, with a description\n'
        "  long enough to wrap\\\n"
        "  \\ onto the next lines.\n"
        "\n"
        '  A second paragraph."\n'
        "summary: 'It''s a single quoted value\n"
        "  that goes on'\n"
        "plain: one two\n"
        "  - three four\n"
        "list:\n"
        "- first item\n"
        "  continued\n"
    )
    data = loads(text)
    assert data["description"] == (
        "The base snap based on the Ubuntu 20.04 release, with a description long enough"
        " to wrap onto the next lines.\nA second paragraph."
    )
    assert data["summary"] == "It's a single quoted value that goes on"
    assert data["plain"] == "one two - three four"
    assert data["list"] == ["first item continued"]
    # How PyYAML writes a value ending in a line break, as in core20's own snap.yaml.
    core20 = "description: 'The base snap based on the Ubuntu 20.04 release.\n\n  '\nname: core20\n"
    assert loads(core20) == {
        "description": "The base snap based on the Ubuntu 20.04 release.\n",
        "name": "core20",
    }
    with pytest.raises(YamlError):
        loads("a: one\n  b: two\n")  # A key cannot continue a value.
    with pytest.raises(YamlError):
        loads('a: "open\nb: x\n')


def test_yaml_reader_reads_every_long_value_pyyaml_wraps():
    yaml = pytest.importorskip("yaml")
    import random
    import string

    random.seed(11)
    alphabet = string.ascii_letters + "   .,;-'\"!?\\:#\n\t()[]{}&*|>é"
    for _ in range(600):
        document = {
            f"k{n}": "".join(random.choice(alphabet) for _ in range(random.randint(0, 300)))
            for n in range(3)
        }
        document["list"] = [document["k0"][::-1]]
        for style in (None, '"', "'"):
            try:
                text = yaml.dump(document, allow_unicode=True, default_style=style, width=60)
            except yaml.YAMLError:
                continue
            assert loads(text) == yaml.safe_load(text), text


def test_closing_quote_in_column_zero_is_accepted():
    data = loads(GTK2_COMMON_THEMES)
    assert data["description"] == "A snap that exports various GTK 2.x theme engines\n"
    assert data["architectures"] == ["amd64"]
    assert data["confinement"] == "strict"


def test_nested_value_may_continue_at_the_mapping_indentation():
    data = loads("apps:\n  app:\n    command: 'run\n    me'\n")
    assert data["apps"]["app"]["command"] == "run me"


def test_line_less_indented_than_the_block_still_fails():
    with pytest.raises(YamlError):
        loads("apps:\n  app:\n    command: 'run\n  me'\n")
