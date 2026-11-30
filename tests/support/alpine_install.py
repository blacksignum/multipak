# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

from multipak.metadata import inspect_package
from multipak.models import (
    ALPINE_ENVIRONMENT,
)

RELEASE = 'NAME="Alpine Linux"\nID=alpine\nVERSION_ID=3.24.3\nPRETTY_NAME="Alpine Linux v3.24"\n'


def install(engine, path, environment=ALPINE_ENVIRONMENT):
    return engine.install(inspect_package(path, engine.runner), environment)
