# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Execute actual Waydroid function bodies with external services supplied by the test."""

import ast
from pathlib import Path

VENDOR = Path(__file__).resolve().parents[2] / "third_party/waydroid"


def function(relative, name, namespace, *, owner=None):
    path = VENDOR / relative
    tree = ast.parse(path.read_text(), filename=str(path))
    body = tree.body
    if owner is not None:
        body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == owner).body
    node = next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    code = compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec")
    scope = dict(namespace)
    exec(code, scope)
    return scope[name]
