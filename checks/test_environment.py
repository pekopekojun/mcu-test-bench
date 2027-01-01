import json
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook

from mtb.environment import collect, rows
from mtb.report import generate

ROOT = Path(__file__).resolve().parents[1]


def test_environment_and_report(tmp_path):
    elf = tmp_path / "dut.elf"
    elf.write_bytes(b"abc")
    data = collect(ROOT, {"elf": str(elf)})
    assert data["packages"]["pytest"] and len(data["pico_main_sha256"]) == 64
    assert data["dut_elf"]["sha256"].startswith("ba7816bf")
    (tmp_path / "environment.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "events.jsonl").write_text("")
    generate(tmp_path)
    sheet = load_workbook(tmp_path / "report.xlsx")["実行環境"]
    assert data["python"] in [row[1].value for row in sheet]


def test_environment_is_best_effort(tmp_path):
    data = collect(tmp_path, {"elf": "missing.elf"})
    assert data["source"] == {"commit": None, "modified": None}
    assert data["pico_main_sha256"] is None and data["dut_elf"]["sha256"] is None
    assert len(rows(data)) > 5
    assert len(rows(None)) == 1  # results saved by an older version


def test_simulation_without_pydwf():
    code = """
import sys
sys.modules["pydwf"] = None
from mtb.bench import RigError
from mtb import connect
with connect({"devices": {"m": {"driver": "sim"}}, "roles": {"uart": "m"}}) as lab:
    assert lab.uart.query("PING") == "PONG"
rig = {"devices": {"d": {"driver": "ad3", "serial": "X"}}, "roles": {"awg": "d"}}
try:
    with connect(rig, hardware=True):
        raise SystemExit("opened")
except RigError as exc:
    assert "pydwf" in str(exc)
"""
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)
