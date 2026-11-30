#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Run the suite or the desktop group, optionally requiring every case to execute."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SkipPolicy:
    def __init__(self, strict):
        self.strict = strict
        self.skipped = []

    def pytest_collectreport(self, report):
        if report.skipped:
            self.skipped.append(report.nodeid)

    def pytest_runtest_logreport(self, report):
        if report.skipped:
            self.skipped.append(report.nodeid)

    def pytest_sessionfinish(self, session):
        if self.strict and self.skipped and session.exitstatus == 0:
            session.exitstatus = 1

    def pytest_terminal_summary(self, terminalreporter):
        if self.strict and self.skipped:
            terminalreporter.write_sep("=", "Required tests were skipped", red=True)
            terminalreporter.write_line(
                "Install the missing prerequisites reported above; "
                "this profile cannot pass with skips."
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="Run only tests/interface")
    parser.add_argument(
        "--strict-skips", action="store_true", help="Fail if any selected test is skipped"
    )
    parser.add_argument("--junitxml", type=Path, help="Write a JUnit XML report")
    args = parser.parse_args()
    if args.junitxml:
        args.junitxml = args.junitxml.expanduser().resolve()
    import pytest

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "src"))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    command = ["tests/interface" if args.desktop else "tests", "-q", "-rs"]
    if args.junitxml:
        args.junitxml.parent.mkdir(parents=True, exist_ok=True)
        command.append(f"--junitxml={args.junitxml}")
    return pytest.main(command, plugins=[SkipPolicy(args.strict_skips)])


if __name__ == "__main__":
    raise SystemExit(main())
