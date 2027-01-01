import inspect
import json
from pathlib import Path

import numpy as np
import pytest

from mtb import tp
from mtb.expectations import recording
from mtb.inspect_target import Inspection
from mtb.report import tables
from mtb.signals import Traces
from mtb.wave import Wave


def test_inclusive_and_failure_evidence(tmp_path):
    with pytest.raises(AssertionError, match="PWM"), recording(tmp_path, "TP99"):
        for value in (15840, 16160, 16161):
            tp.expect_range(
                actual=value, minimum=15840, maximum=16160, unit="Hz", description="PWM"
            )
    report = json.loads((tmp_path / "checks.json").read_text(encoding="utf-8"))
    assert report["id"] == "TP99"
    assert [(r["actual"], r["result"]) for r in report["checks"]] == [
        (15840, "PASS"),
        (16160, "PASS"),
        (16161, "FAIL"),
    ]
    assert report["checks"][-1]["unit"] == "Hz"


def test_bytes_and_isolation(tmp_path):
    with pytest.raises(AssertionError), recording(tmp_path, "TP07"):
        tp.expect_equal(actual=b"\x00", expected=b"\xff", description="SPI")
    (row,) = json.loads((tmp_path / "checks.json").read_text())["checks"]
    assert row["expected"] == {"hex": "FF"}
    assert row["actual"] == {"hex": "00"}
    assert row["result"] == "FAIL"
    with recording(tmp_path, "TP08"):
        pass
    assert not json.loads((tmp_path / "checks.json").read_text())["checks"]


def test_invalid_bounds():
    with pytest.raises(ValueError):
        tp.expect_range(actual=1, minimum=2, maximum=1, description="invalid")


def test_catalog_checks():
    cases = json.loads(
        (Path(__file__).resolve().parents[1] / "docs/tp_catalog.json").read_text(
            encoding="utf-8"
        )
    )["cases"]
    checks = {
        case["id"]: [s["check"] for s in case["steps"] if "check" in s]
        for case in cases
    }
    assert checks["TP01"][0] == dict(
        operator="range",
        minimum=15840,
        maximum=16160,
        unit="Hz",
        description="PWM周波数",
    )
    assert checks["TP11"][1]["expected"] == "SHORT"
    assert checks["TP09"][-1]["expected"] == {"expression": "trace.rising_edges"}


@pytest.mark.parametrize(
    "value, saved",
    [
        (np.int64(3), 3),
        (np.bool_(True), True),
        (np.float32(0.5), 0.5),
        (bytearray(b"\x5a"), {"hex": "5A"}),
        ([np.int64(1), b"\x01"], [1, {"hex": "01"}]),
        ({1, 2}, "{1, 2}"),
    ],
)
def test_evidence_accepts_measured_types(tmp_path, value, saved):
    with recording(tmp_path, "TP99"):
        tp.expect_equal(actual=value, expected=value, description="type")
    (row,) = json.loads((tmp_path / "checks.json").read_text("utf-8"))["checks"]
    assert (row["actual"], row["expected"], row["result"]) == (saved, saved, "PASS")


def test_checks_inside_mtb_report_the_tp_line(tmp_path):
    """A helper's own line number could match an unrelated step of the TP."""

    def here():
        return inspect.currentframe().f_back.f_lineno

    def action(index, rng):
        lines.append(here() + 1)
        tp.expect_equal(actual=1, expected=1, description="endurance")

    probe = Inspection()
    probe.read_variable = lambda name: 1
    wave = Wave([0, 1, 0, 1, 0], 10e6, "bit")
    pair = Traces({"a": wave, "b": wave})
    lines = []
    with recording(tmp_path, "TP99"), pytest.raises(AssertionError, match="overlap"):
        lines.append(here() + 1)
        tp.expect_equal(actual=1, expected=1, description="direct")
        tp.endurance(action, folder=tmp_path, iterations=1)
        lines.append(here() + 1)
        probe.wait_variable("ready", expected=1, timeout_ms=100)
        lines.append(here() + 1)
        pair.deadtimes_ns("a", "b")
    rows = json.loads((tmp_path / "checks.json").read_text("utf-8"))["checks"]
    assert [r["line"] for r in rows] == lines

    spec = dict.fromkeys(
        "category1 category2 category3 viewpoint preparation description criteria".split(),
        "",
    )
    steps = [dict(line=lines[-1], operation="measure")]
    # Every line of the helper modules stands for an unrelated step.
    steps += [dict(line=n, operation="other") for n in range(1, 400) if n not in lines]
    spec.update(id="TP99", nodeid="n", images=[], steps=steps)
    (tmp_path / "events.jsonl").write_text("")
    case = tmp_path / "case"
    case.mkdir()
    (case / "case.json").write_text(json.dumps(spec))
    (case / "checks.json").write_text((tmp_path / "checks.json").read_text("utf-8"))
    detail = tables(tmp_path)[1]
    assert [r[2] for r in detail if r[-1] == "FAIL"] == ["measure"]
