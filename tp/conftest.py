"""Fixtures for role-based test plans. Each test owns its instruments."""

import json
import re
import time

import pytest

from mtb import DRIVERS, connect
from mtb.api import ROLES
from mtb.catalog import case_id, export
from mtb.environment import collect
from mtb.deadline import collect_boards, limit
from mtb.expectations import encode, recording
from mtb.images import check_images
from mtb.plan import snapshot


@pytest.fixture
def drivers():
    return DRIVERS.copy()


@pytest.fixture
def contracts():
    return ROLES.copy()


@pytest.fixture(scope="session")
def run_dir(pytestconfig):
    root = pytestconfig.mtb_dir
    root.mkdir(parents=True, exist_ok=True)
    (root / "requirements.json").write_text(
        json.dumps(pytestconfig.requirements), encoding="utf8"
    )
    (root / "environment.json").write_text(
        json.dumps(
            collect(pytestconfig.rootpath, pytestconfig.mtb_settings),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return root


@pytest.fixture
def evidence_dir(request, run_dir):
    name = re.sub(r"[^a-zA-Z0-9_.-]", "_", request.node.nodeid)
    folder = run_dir / name
    folder.mkdir(exist_ok=False)
    request.node.mtb_folder = folder
    return folder


@pytest.fixture
def lab(pytestconfig, drivers, contracts, evidence_dir, request):
    profile = pytestconfig.mtb_profile
    settings = pytestconfig.mtb_settings
    (evidence_dir / "target.json").write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )
    (evidence_dir / "rig.json").write_text(
        json.dumps(profile, indent=2), encoding="utf-8"
    )

    def record_version(name, value):
        path = evidence_dir.parent / "environment.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        values = data.setdefault("firmware", {}).setdefault(name, [])
        if value not in values:
            values.append(value)
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    def log(event):
        if event.get("op") == "hello" and isinstance(event.get("reply"), dict):
            hello = event["reply"]
            record_version(
                "Pico FW " + str(hello.get("uid", "?")), str(hello.get("fw", "不明"))
            )
        with (evidence_dir / "events.jsonl").open("a", encoding="utf-8") as f:
            print(
                json.dumps(
                    dict(event, time_ns=time.time_ns(), test=request.node.nodeid)
                ),
                file=f,
            )

    if pytestconfig.flash_state == "failed":
        pytest.fail("Earlier firmware programming failed")

    def timeout_record(reason):
        event = dict(
            bench=evidence_dir.parent.parent.name,
            test=request.node.nodeid,
            phase="watchdog",
            result="EXECUTION_ERROR",
            detail=reason,
        )
        with (evidence_dir.parent / "events.jsonl").open("a", encoding="utf-8") as f:
            print(json.dumps(event), file=f)

    marker = request.node.get_closest_marker("pico_timeout")
    seconds = marker.args[0] if marker else None
    with (
        collect_boards() as boards,
        connect(
            profile,
            hardware=pytestconfig.getoption("hardware"),
            log=log,
            drivers=drivers,
            contracts=contracts,
            signals=settings.get("signals"),
        ) as connected,
        limit(boards, seconds, timeout_record),
    ):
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
            if settings.get("read_dut_version"):
                answer = connected.uart.query("VERSION?")
                if (
                    not re.fullmatch(r"V:[a-zA-Z0-9._-]{1,8}", answer)
                    or answer == "V:unknown"
                ):
                    pytest.fail("DUT version missing or malformed")
                record_version("DUT FW", answer[2:])
            yield connected
        finally:
            if settings.get("resume_after"):
                connected.debug.resume()


@pytest.fixture
def hardware_only(pytestconfig):
    """Request this only for DUT behaviour that the simulation does not model."""
    if not pytestconfig.getoption("hardware"):
        pytest.skip("Not modelled in simulation. Verify on hardware")


@pytest.fixture
def record(evidence_dir):
    def save(**measurements):
        (evidence_dir / "measurements.json").write_text(
            json.dumps(measurements, indent=2, allow_nan=False, default=encode),
            encoding="utf-8",
        )

    return save


def pytest_collection_modifyitems(config, items):
    """A hardware run must use one wiring arrangement."""
    for item in items:
        marks = list(item.iter_markers("pico_timeout"))
        if marks and (
            len(marks) != 1
            or len(marks[0].args) != 1
            or marks[0].kwargs
            or type(marks[0].args[0]) is not int
            or not 1 <= marks[0].args[0] <= 2147483
            or "lab" not in item.fixturenames
        ):
            raise pytest.UsageError(
                "Use one @pytest.mark.pico_timeout(positive_integer_seconds) with lab"
            )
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
    folder = item.funcargs.get("evidence_dir")
    if folder is None:
        pytest.fail("Image evidence requires the evidence_dir fixture")
    try:
        result = yield
    finally:
        invalid = check_images(folder, item.mtb_case_id, images)
    if invalid:
        pytest.fail("Missing or invalid image evidence: " + ", ".join(invalid))
    return result


@pytest.fixture(scope="session")
def cases(pytestconfig):
    return {c["id"]: c for c in export(pytestconfig.rootpath / "tp")["cases"]}


@pytest.fixture(autouse=True)
def capture_checks(request, evidence_dir, cases):
    params = request.node.callspec.params if hasattr(request.node, "callspec") else {}
    key = request.node.mtb_case_id = case_id(request.function.tp_case.id, params)
    spec = cases[key]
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
    folder = getattr(item, "mtb_folder", None)
    if folder and report.failed:
        try:
            if report.when == "call" or not (folder / "failure.json").exists():
                lab = item.funcargs.get("lab") if report.when == "call" else None
                snapshot(lab, item.config.mtb_settings, folder, str(report.longrepr))
        except Exception as exc:
            report.sections.append(("Diagnostic error", str(exc)))
    return report


@pytest.fixture
def uart_jumper(lab, pytestconfig):
    """Switch only this test's simulated UART from the DUT to a physical loop."""
    if not pytestconfig.getoption("hardware"):
        from mtb.sim import UARTJumper

        lab.uart.bench.link.uart_jumper = UARTJumper()
