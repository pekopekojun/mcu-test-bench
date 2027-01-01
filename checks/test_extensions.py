import json
from pathlib import Path

import numpy as np
import pytest
from openpyxl import load_workbook

from mtb.bench import RigError
from mtb import connect, plan, tp
from mtb.expectations import recording
from mtb.report import generate
from mtb.signals import Traces
from mtb.wave import Wave


def test_wait_deadline_and_results(monkeypatch, tmp_path):
    now = [0.0]
    monkeypatch.setattr(plan, "monotonic", lambda: now[0])

    def advance(t):
        now[0] += t

    monkeypatch.setattr(plan, "sleep", advance)
    with recording(tmp_path, "TP99"):
        assert (
            tp.wait_until(
                condition=lambda: now[0] >= 0.02,
                interval_ms=10,
                timeout_ms=50,
                description="ok",
            )
            == 20
        )
        with pytest.raises(AssertionError):
            tp.wait_until(condition=lambda: False, timeout_ms=15, description="timeout")
    data = json.loads((tmp_path / "checks.json").read_text())
    assert [r["result"] for r in data["checks"]] == ["PASS", "FAIL"]
    assert data["checks"][-1]["actual"] == pytest.approx(15)


def test_signals_and_failure(tmp_path):
    cfg = json.loads((Path(__file__).parents[1] / "profiles/sim.json").read_text())
    with connect(cfg, signals={"U": 2, "UN": 3}) as lab:
        pair = lab.logic.capture(signals=["U", "UN"])
        assert np.all(pair.deadtimes_ns("U", "UN") == 1000)
        assert np.all(pair.deadtimes_ns("UN", "U") == 1000)
        period, width = pair.measure_period("U"), pair.measure_width("U")
        assert period.count > 1 and period.jitter_ns == 0
        assert pair.phase_deg("U", "UN") == pytest.approx(180)
        assert width.min_ns == width.max_ns == 24000
        assert np.all(pair.delays_ns("U", "UN") == 25000)
        plan.snapshot(lab, {"failure_variables": ["unknown"]}, tmp_path, "fault")
        assert (tmp_path / "failure_logic.png").exists()
        assert (
            "variable.unknown"
            in json.loads((tmp_path / "failure.json").read_text())["errors"]
        )
        with pytest.raises(ValueError):
            lab.logic.capture(signals=["U", 2])


def test_overlap_and_zero(tmp_path):
    wave = Wave([0, 1, 0, 1, 0], 10e6, "bit")
    inverse = Wave([1, 0, 1, 0, 1], 10e6, "bit")
    pair = Traces({"a": wave, "b": inverse})
    assert pair.deadtimes_ns("a", "b").min() == pair.deadtimes_ns("b", "a").min() == 0
    # Reported as a DUT failure with evidence, not as a bench error.
    with recording(tmp_path, "TP99"), pytest.raises(AssertionError, match="overlap"):
        Traces({"a": wave, "b": wave}).deadtimes_ns("a", "b")
    (row,) = json.loads((tmp_path / "checks.json").read_text("utf-8"))["checks"]
    assert (row["actual"], row["expected"], row["result"]) == (2, 0, "FAIL")


def test_flash_guards(tmp_path):
    cfg = {
        "devices": {"probe": {"driver": "cmsisdap", "uid": "ABC"}},
        "roles": {"debug": "probe"},
    }
    for hw in (True, False):
        with pytest.raises(RigError):
            plan.configure(cfg, None, hw, True)
    board = tmp_path / "dut.json"
    board.write_text(
        json.dumps(
            dict(
                target="demo", pack="test.pack", elf="test.elf", identity={"address": 1}
            )
        )
    )
    updated, _ = plan.configure(cfg, board, True, True)
    assert updated["devices"]["probe"]["allow_flash"]
    assert "allow_flash" not in cfg["devices"]["probe"]
    with pytest.raises(RigError, match="allow|flash"):
        plan.configure(updated, None, True, False)


def test_report_does_not_pass_teardown_failure(tmp_path):
    folder = tmp_path / "tp"
    folder.mkdir()
    spec = dict(
        id="TP1",
        nodeid="case",
        category1="=2+2",
        category2="B",
        category3="C",
        viewpoint="v",
        criteria="c",
        preparation="p",
        description="<tag>",
        images=[],
        steps=[dict(line=42, check=dict(operator="equal", expected=1))],
    )
    (folder / "case.json").write_text(json.dumps(spec))
    (tmp_path / "events.jsonl").write_text(
        "\n".join(
            json.dumps(
                dict(
                    test="case",
                    phase=p,
                    result="EXECUTION_ERROR" if p == "teardown" else "PASSED",
                )
            )
            for p in ("setup", "call", "teardown")
        )
    )
    assert generate(tmp_path) == {"ERROR": 1}
    book = load_workbook(tmp_path / "report.xlsx")
    assert book.worksheets[0]["C2"].data_type == "s"
    assert book.worksheets[1]["K2"].value == "NOT RUN"
    assert "&lt;tag&gt;" in (tmp_path / "report.html").read_text(encoding="utf-8")


def test_halted_restores_only_running_cpu():
    from unittest.mock import Mock

    from mtb.debug import Debug

    for halted in (True, False):
        target = Mock()
        target.is_halted.return_value = halted
        probe = Debug(target, Mock())
        with pytest.raises(ValueError), probe.halted():
            raise ValueError("failed while inspecting")
        assert target.halt.call_count == target.resume.call_count == int(not halted)


def test_wait_catalog_and_ram_example():
    import ast

    from mtb.catalog import steps

    source = (Path(__file__).parents[1] / "docs/automation.md").read_text(
        encoding="utf-8"
    )
    code = source.split("```python\n", 1)[1].split("```", 1)[0]
    rows = list(steps(ast.parse(code).body, code, {}))
    assert rows[-1]["check"]["operator"] == "wait"
    assert rows[-1]["check"]["maximum"] == 500
