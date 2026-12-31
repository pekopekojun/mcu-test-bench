"""Fixtures for role-based test plans. Each test owns its instruments."""

import inspect
import json
import re
import time

import pytest

from hil import DRIVERS, connect
from hil.api import ROLES
from hil.catalog import case_id, metadata
from hil.images import check_images


@pytest.fixture
def drivers():
    return DRIVERS.copy()


@pytest.fixture
def contracts():
    return ROLES.copy()


@pytest.fixture
def evidence_dir(request, pytestconfig):
    folder = pytestconfig.hil_dir / re.sub(r"[^a-zA-Z0-9_.-]", "_", request.node.nodeid)
    folder.mkdir(parents=True, exist_ok=False)
    return folder


@pytest.fixture
def lab(pytestconfig, drivers, contracts, evidence_dir, request):
    profile = pytestconfig.hil_profile
    (evidence_dir / "rig.json").write_text(
        json.dumps(profile, indent=2), encoding="utf-8"
    )

    def log(event):
        with (evidence_dir / "events.jsonl").open("a", encoding="utf-8") as f:
            print(
                json.dumps(
                    dict(event, time_ns=time.time_ns(), test=request.node.nodeid)
                ),
                file=f,
            )

    with connect(
        profile,
        hardware=pytestconfig.getoption("hardware"),
        log=log,
        drivers=drivers,
        contracts=contracts,
    ) as connected:
        yield connected


@pytest.fixture
def record(evidence_dir):
    def save(**measurements):
        (evidence_dir / "measurements.json").write_text(
            json.dumps(measurements, indent=2, allow_nan=False), encoding="utf-8"
        )

    return save


def pytest_collection_modifyitems(config, items):
    """A hardware run must use one wiring arrangement."""
    if config.getoption("hardware") and len({item.path for item in items}) > 1:
        raise pytest.UsageError(
            "Select one TP file per hardware run. Wiring differs between files."
        )


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """Fail a passing test on missing evidence, preserving earlier DUT failures."""
    tp, _, _, images = metadata(inspect.getdoc(item.obj) or "")
    if not images:
        return (yield)
    params = item.callspec.params if hasattr(item, "callspec") else {}
    folder = item.funcargs.get("evidence_dir")
    if folder is None:
        pytest.fail("Image evidence requires the evidence_dir fixture")
    try:
        result = yield
    finally:
        invalid = check_images(folder, case_id(tp, params), images)
    if invalid:
        pytest.fail("Missing or invalid image evidence: " + ", ".join(invalid))
    return result
