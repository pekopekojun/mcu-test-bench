"""Fixtures for role-based test plans. Each test owns its instruments."""

import json
import re
import time

import pytest

from hil import DRIVERS, connect
from hil.api import ROLES
from hil.catalog import case_id
from hil.expectations import recording
from hil.images import check_images
from hil.plan import snapshot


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
    (pytestconfig.hil_dir / "requirements.json").write_text(
        json.dumps(pytestconfig.requirements), encoding="utf8"
    )
    request.node.hil_folder = folder
    return folder


@pytest.fixture
def lab(pytestconfig, drivers, contracts, evidence_dir, request):
    profile = pytestconfig.hil_profile
    settings = pytestconfig.hil_settings
    (evidence_dir / "target.json").write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )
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

    if pytestconfig.flash_state == "failed":
        pytest.fail("Earlier firmware programming failed")
    with connect(
        profile,
        hardware=pytestconfig.getoption("hardware"),
        log=log,
        drivers=drivers,
        contracts=contracts,
        signals=settings.get("signals"),
    ) as connected:
        if pytestconfig.flash_state == "pending":
            pytestconfig.flash_state = "failed"
            connected.debug.flash()
            pytestconfig.flash_state = "verified"
            profile["devices"][profile["roles"]["debug"]].pop("allow_flash", None)
        try:
            if settings.get("reset_before"):
                connected.debug.reset()
            if settings.get("settle_ms"):
                time.sleep(settings["settle_ms"] / 1000)
            yield connected
        finally:
            if settings.get("resume_after"):
                connected.debug.resume()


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
    images = item.obj.tp_images
    if not images:
        return (yield)
    params = item.callspec.params if hasattr(item, "callspec") else {}
    folder = item.funcargs.get("evidence_dir")
    if folder is None:
        pytest.fail("Image evidence requires the evidence_dir fixture")
    try:
        result = yield
    finally:
        invalid = check_images(folder, case_id(item.obj.tp_case.id, params), images)
    if invalid:
        pytest.fail("Missing or invalid image evidence: " + ", ".join(invalid))
    return result


@pytest.fixture(autouse=True)
def capture_checks(request, evidence_dir):
    params = request.node.callspec.params if hasattr(request.node, "callspec") else {}
    from hil.catalog import export

    key = case_id(request.function.tp_case.id, params)
    if not hasattr(request.config, "hil_cases"):
        request.config.hil_cases = {
            c["id"]: c for c in export(request.config.rootpath / "tp")["cases"]
        }
    spec = request.config.hil_cases[key]
    (evidence_dir / "case.json").write_text(
        json.dumps(
            dict(spec, nodeid=request.node.nodeid), ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )
    with recording(evidence_dir, key):
        yield


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    folder = getattr(item, "hil_folder", None)
    if folder and report.failed:
        try:
            if report.when == "call" or not (folder / "failure.json").exists():
                lab = item.funcargs.get("lab") if report.when == "call" else None
                snapshot(lab, item.config.hil_settings, folder, str(report.longrepr))
        except Exception as exc:
            report.sections.append(("Diagnostic error", str(exc)))
    return report
