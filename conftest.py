import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bench import Bench, Dut, RigError, SimLink, UsbLink


def pytest_addoption(parser):
    parser.addoption(
        "--requirements-json", help="JSON array of expected requirement IDs"
    )
    parser.addoption(
        "--reports", action="store_true", help="Save Excel and HTML TP reports"
    )
    parser.addoption("--dut", help="Target JSON, separate from instrument rig")
    parser.addoption(
        "--flash-fw",
        action="store_true",
        help="Program configured ELF once before first TP using local DFP",
    )

    parser.addoption("--rig", help="JSON profile for tp/ (default profiles/sim.json)")
    parser.addoption(
        "--hardware", action="store_true", help="Allow real devices for tp/"
    )
    parser.addoption(
        "--bench",
        choices=["sim-a", "sim-b", "pico-loop", "pico-a", "pico-b"],
        default="sim-a",
    )
    parser.addoption("--port", help="Pico USB CDC path")
    parser.addoption(
        "--i2c", action="store_true", help="Enable additional I2C cases on pico-a/b"
    )
    parser.addoption(
        "--inject", choices=["none", "lost-edge", "open-wire"], default="none"
    )


def pytest_configure(config):
    mode = config.getoption("bench")
    if mode.startswith("pico-"):
        if not config.getoption("port") or config.getoption("inject") != "none":
            raise pytest.UsageError(
                "Set --port for a Pico bench. --inject is simulation only."
            )
        if getattr(config.option, "numprocesses", None):
            raise pytest.UsageError("One worker per physical bench. Disable xdist.")
    elif config.getoption("port"):
        raise pytest.UsageError("A physical port is invalid in simulation.")
    if mode == "pico-loop" and config.getoption("i2c"):
        raise pytest.UsageError("--i2c requires a DUT.")
    config.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def pytest_collection_modifyitems(config, items):
    mode = config.getoption("bench")
    rig = config.getoption("rig")
    real = config.getoption("hardware")
    tp_dir = config.rootpath / "tp"
    config.has_tp = any(tp_dir in item.path.parents for item in items)
    if (
        real
        or rig
        or config.has_tp
        or config.getoption("reports")
        or config.getoption("requirements_json")
        or config.getoption("dut")
        or config.getoption("flash_fw")
    ):
        if not config.has_tp or any(tp_dir not in item.path.parents for item in items):
            raise pytest.UsageError(
                "Run tp/ separately. Example: python -m pytest tp --rig=profiles/sim.json"
            )
        if (
            mode != "sim-a"
            or config.getoption("inject") != "none"
            or config.getoption("i2c")
        ):
            raise pytest.UsageError(
                "Use --rig alone for tp/, without legacy test options."
            )
        if real and (not rig or getattr(config.option, "numprocesses", None)):
            raise pytest.UsageError(
                "Hardware requires an explicit profile and one worker"
            )
        path = Path(rig) if rig else config.rootpath / "profiles" / "sim.json"
        try:
            from hil.plan import configure

            config.hil_profile, config.hil_settings = configure(
                json.loads(path.read_text(encoding="utf-8-sig")),
                config.getoption("dut")
                or (None if real else config.rootpath / "targets" / "sim.json"),
                real,
                config.getoption("flash_fw"),
            )
            ids = config.getoption("requirements_json")
            config.requirements = (
                json.loads(Path(ids).read_text(encoding="utf-8-sig")) if ids else []
            )
            if not isinstance(config.requirements, list) or not all(
                isinstance(v, str) and v.strip() for v in config.requirements
            ):
                raise ValueError("Expected JSON list of requirement IDs")
            config.flash_state = (
                "pending" if config.getoption("flash_fw") else "disabled"
            )
        except (
            ValueError,
            OSError,
            RigError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            raise pytest.UsageError(str(exc)) from exc
        config.hil_dir = (
            Path("artifacts") / ("hardware" if real else "simulation") / config.run_id
        )
        return
    keep, drop = [], []
    for item in items:
        if "tests" not in item.path.parts:
            keep.append(item)
            continue
        loop = bool(item.get_closest_marker("loop"))
        i2c = bool(item.get_closest_marker("i2c"))
        selected = loop == (mode == "pico-loop")
        if i2c and not (mode.startswith("sim-") or config.getoption("i2c")):
            selected = False
        (keep if selected else drop).append(item)
    items[:] = keep
    config.hook.pytest_deselected(items=drop)


def pytest_terminal_summary(terminalreporter, config):
    mode = config.getoption("bench")
    if getattr(config, "has_tp", False):
        if hasattr(config, "hil_dir"):
            terminalreporter.write_line(f"TP | {config.hil_dir}")
        return
    kind = "SIMULATION ONLY" if mode.startswith("sim-") else "PHYSICAL BENCH"
    terminalreporter.write_line(f"Bench {mode} | {kind} | Run {config.run_id}")


@pytest.fixture(scope="session")
def link(pytestconfig):
    mode = pytestconfig.getoption("bench")
    if mode.startswith("sim-"):
        link = SimLink(mode[-1], pytestconfig.getoption("inject"))
    else:
        link = UsbLink(pytestconfig.getoption("port"))
    try:
        yield link
    finally:
        link.close()


@pytest.fixture
def bench(link, request, pytestconfig):
    mode = pytestconfig.getoption("bench")
    folder = Path("artifacts") / mode / pytestconfig.run_id
    folder.mkdir(parents=True, exist_ok=True)

    def log(event):
        event.update(bench=mode, test=request.node.nodeid)
        with (folder / "events.jsonl").open("a", encoding="utf-8") as stream:
            print(json.dumps(event, ensure_ascii=False), file=stream)

    hw = Bench(link, log)
    try:
        hw.call("release")
        yield hw
    finally:
        hw.call("release")


@pytest.fixture
def dut(bench, pytestconfig):
    return Dut(bench, pytestconfig.getoption("bench")[-1])


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Keep infrastructure exceptions separate in the event log. pytest still fails both."""
    outcome = yield
    report = outcome.get_result()
    tp = getattr(item.config, "has_tp", False)
    if not tp and "tests" not in item.path.parts:
        return
    mode = item.config.getoption("bench")
    if report.failed:
        category = (
            "EXPECTATION_FAILED"
            if call.excinfo and isinstance(call.excinfo.value, AssertionError)
            else "EXECUTION_ERROR"
        )
    else:
        category = report.outcome.upper()
    if tp:
        folder = item.config.hil_dir
        mode = folder.parent.name
    else:
        folder = Path("artifacts") / mode / item.config.run_id
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "events.jsonl").open("a", encoding="utf-8") as stream:
        event = dict(bench=mode, test=report.nodeid, phase=report.when, result=category)
        if report.failed:
            event["detail"] = str(report.longrepr)
        print(json.dumps(event, ensure_ascii=False), file=stream)


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if (
        config.getoption("reports")
        and hasattr(config, "hil_dir")
        and (config.hil_dir / "events.jsonl").exists()
    ):
        from hil.report import generate

        generate(config.hil_dir)
