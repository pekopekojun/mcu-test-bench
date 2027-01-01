import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import Mock
import pytest
from mtb.bench import UsbLink, RigError, Bench
from mtb.sim_pico import SimPico
from mtb.sim import UARTJumper
from mtb.deadline import limit
from mtb.report import tables
from threading import Event


def test_uart_wiring():
    pico = SimPico()
    assert pico.call("line", text="PING") == "PONG"
    pico.uart_jumper = UARTJumper()
    for text in ("PICO0124", "PING", "X" * 64):
        assert pico.call("line", text=text) == text
    pico.uart_jumper.connected = False
    assert pico.call("line", text="PING") == ""


def test_fail_and_error_evidence(tmp_path):
    root = Path(__file__).resolve().parents[1]
    for name in ("conftest.py", "pytest.ini"):
        shutil.copy(root / name, tmp_path)
    for name in ("mtb", "tp", "profiles", "targets"):
        shutil.copytree(
            root / name,
            tmp_path / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.local.json"),
        )
    (tmp_path / "tp/test_stall.py").write_text(
        """
import pytest
import time
from mtb import tp
@pytest.mark.pico_timeout(1)
@tp.case(id="TP98",category1="GPIO",category2="output",category3="timeout",preparation="sim",description="stall",criteria="release",viewpoint="timeout")
def test_tp98_stall(lab):
    lab.gpio.high(20)
    time.sleep(1.3)
    tp.expect_equal(actual=lab.gpio.read(21),expected=1,description="input")
""",
        encoding="utf8",
    )
    with (tmp_path / "tp/conftest.py").open("a", encoding="utf8") as f:
        f.write("""
@pytest.fixture(autouse=True)
def damage(monkeypatch):
    from mtb.sim import UARTJumper
    from mtb.sim_pico import SimPico
    original=SimPico._op_burst
    monkeypatch.setattr(SimPico,"_op_burst",lambda self,op,args:original(self,op,args)^1)
    monkeypatch.setattr(UARTJumper,"transfer",lambda self,text:"")
""")
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tp",
            "-k",
            "tp04 or tp05 or tp09 or tp19 or tp20 or tp98",
        ],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf8",
        errors="replace",
        timeout=60,
    )
    assert run.returncode == 1, run.stdout + run.stderr
    (folder,) = (tmp_path / "artifacts/simulation").iterdir()
    summary = tables(folder)[0][1:]
    events = [
        json.loads(line)
        for line in (folder / "events.jsonl").read_text(encoding="utf8").splitlines()
    ]
    assert any(
        e["phase"] == "watchdog"
        and e["result"] == "EXECUTION_ERROR"
        and "tp98" in e["test"]
        for e in events
    ), run.stdout
    assert len(summary) == 8
    for key, result, *_ in summary:
        assert (
            result
            == {
                "TP04": "PASS",
                "TP05": "ERROR",
                "TP09": "ERROR",
                "TP19": "FAIL",
                "TP20": "FAIL",
                "TP98": "ERROR",
            }[key[:4]]
        )
    failures = []
    for path in folder.glob("*/checks.json"):
        for row in json.loads(path.read_text(encoding="utf8"))["checks"]:
            if row["result"] == "FAIL":
                failures.append((row["expected"], row["actual"]))
    assert ("PICO0123", "") in failures
    for expected in (2, 0xAAAA, 0xAAAAAAAA):
        assert (expected, expected ^ 1) in failures


def test_stalled_test_stops_and_latches():
    pico = SimPico()
    stopped = Event()
    bench = Bench(
        pico, lambda event: stopped.set() if event["op"] == "release" else None
    )
    errors = []
    with pytest.raises(RigError, match="Pico timeout"):
        with limit([bench], 0.1, errors.append):
            bench.call("gpio_write", pin=20, level=1)
            assert stopped.wait(3)
            assert not pico.levels
            with pytest.raises(RigError, match="disabled"):
                bench.call("gpio_write", pin=20, level=1)
    assert errors == ["Pico timeout after 0.1 s"]


def test_maximum_sequence_write(monkeypatch):
    import serial

    dev = Mock(write_timeout=1)
    monkeypatch.setattr(serial, "Serial", lambda *a, **k: dev)
    link = UsbLink("mock")

    def write(wire):
        assert len(wire) > 11000
        assert dev.write_timeout == 6
        return len(wire)

    dev.write.side_effect = write
    for _ in range(3):
        dev.read_until.return_value = (
            b"@" + json.dumps({"seq": link.seq + 1, "value": True}).encode() + b"\n"
        )
        assert link.call("sequence", steps=[(15, 20000)] * 1024)
        assert dev.write_timeout == 1
    dev.write.side_effect = None
    dev.write.return_value = 1
    with pytest.raises(RigError, match="Incomplete"):
        link.call("sequence", steps=[(15, 20000)] * 1024)
    assert dev.write_timeout == 1
