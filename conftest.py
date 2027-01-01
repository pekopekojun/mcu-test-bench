import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mtb.bench import RigError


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


def pytest_configure(config):
    config.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def pytest_collection_modifyitems(config, items):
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
        _configure_tp(config, items, tp_dir, rig, real)


def pytest_terminal_summary(terminalreporter, config):
    if hasattr(config, "mtb_dir"):
        terminalreporter.write_line(f"TP | {config.mtb_dir}")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Keep infrastructure exceptions separate in the event log. pytest still fails both."""
    outcome = yield
    report = outcome.get_result()
    if not getattr(item.config, "has_tp", False):
        return
    if report.failed:
        category = (
            "EXPECTATION_FAILED"
            if call.excinfo and isinstance(call.excinfo.value, AssertionError)
            else "EXECUTION_ERROR"
        )
    else:
        category = report.outcome.upper()
    folder = item.config.mtb_dir
    mode = folder.parent.name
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
        and hasattr(config, "mtb_dir")
        and (config.mtb_dir / "events.jsonl").exists()
    ):
        from mtb.report import generate

        generate(config.mtb_dir)


def _configure_tp(config, items, tp_dir, rig, real):
    if not config.has_tp or any(tp_dir not in item.path.parents for item in items):
        raise pytest.UsageError(
            "Run tp/ separately. Example: python -m pytest tp --rig=profiles/sim.json"
        )
    if real and (not rig or getattr(config.option, "numprocesses", None)):
        raise pytest.UsageError("Hardware requires an explicit profile and one worker")
    path = Path(rig) if rig else config.rootpath / "profiles" / "sim.json"
    try:
        from mtb.plan import configure

        config.mtb_profile, config.mtb_settings = configure(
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
        config.flash_state = "pending" if config.getoption("flash_fw") else "disabled"
    except (
        ValueError,
        OSError,
        RigError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        raise pytest.UsageError(str(exc)) from exc
    config.mtb_dir = (
        Path("artifacts") / ("hardware" if real else "simulation") / config.run_id
    )
