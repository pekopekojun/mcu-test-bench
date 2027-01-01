"""Keep examples, role bindings and report output in sync with the code."""

import json
import re
from contextlib import contextmanager
from pathlib import Path

import pytest
from mtb.bench import RigError
from mtb import DRIVERS, Driver, Lab, connect
from mtb.api import ROLES
from mtb.bridge import simulated_bridge
from mtb.report import tables
from mtb.sim_pico import SimPico

ROOT = Path(__file__).resolve().parents[1]


def test_docs_local_links():
    pages = [
        ROOT / "README.md",
        ROOT / "AGENTS.md",
        *(ROOT / "docs").glob("*.md"),
        *(ROOT / "hardware").rglob("*.md"),
    ]
    for page in pages:
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf8")):
            if "://" in link:
                continue
            path, _, anchor = link.partition("#")
            target = page.parent / path if path else page
            assert target.exists(), (page, link)
            if anchor:
                assert f'id="{anchor}"' in target.read_text(encoding="utf8"), (
                    page,
                    link,
                )


def test_html_links():
    """Pages may be saved alone, so they use absolute links to this repository."""
    base = "https://github.com/pekopekojun/mcu-test-bench/blob/main/"
    for page in [*(ROOT / "docs").glob("*.html"), *(ROOT / "hardware").glob("*.html")]:
        for link in re.findall(r'<a href="([^"]+)"', page.read_text(encoding="utf8")):
            assert "://" in link, (page, link)
            if link.startswith(base):
                path, _, anchor = link.removeprefix(base).partition("#")
                target = ROOT / path
                assert target.exists(), (page, link)
                if anchor:
                    text = target.read_text(encoding="utf8")
                    assert f'id="{anchor}"' in text, (page, link)


def test_wiring_card_lists_every_tp():
    page = (ROOT / "hardware/wiring.html").read_text(encoding="utf8")
    block = page.split("const cases=[", 1)[1].split("];", 1)[0]
    listed = set()
    for name in re.findall(r'^ ?\["([\d /]+)"', block, re.M):
        listed.update(f"TP{int(number):02}" for number in name.split("/"))
    cases = json.loads((ROOT / "docs/tp_catalog.json").read_text(encoding="utf8"))
    every = {re.match(r"TP\d+", case["id"])[0] for case in cases["cases"]}
    assert listed == every - {"TP08", "TP15"}  # power supply and SWD


def test_status_lists_every_tp():
    status = (ROOT / "docs/status.md").read_text(encoding="utf8")
    listed = re.findall(r"^\| (TP\d+) \|", status, re.M)
    cases = json.loads((ROOT / "docs/tp_catalog.json").read_text(encoding="utf8"))
    assert listed == sorted({re.match(r"TP\d+", c["id"])[0] for c in cases["cases"]})


def test_templates_and_simulation():
    assert set(ROLES) == set(Lab.__annotations__)
    for file in (ROOT / "profiles").glob("*.json"):
        if file.name.endswith(".local.json"):
            continue
        cfg = json.loads(file.read_text(encoding="utf8"))
        assert cfg["roles"].keys() <= ROLES.keys()
        assert set(cfg["roles"].values()) == cfg["devices"].keys()
        assert all(device["driver"] in DRIVERS for device in cfg["devices"].values())
    sim = json.loads((ROOT / "profiles/sim.json").read_text())
    with connect(sim, signals={"U": 2}) as lab:
        assert all(lab.role(name) is not None for name in ROLES)
        single = lab.logic.capture_bit(line="U")
        pair = lab.logic.capture(signals=["U", 3])
        assert single.rising_edges > 0
        assert (single.samples == pair["U"].samples).all()
        with pytest.raises(RigError, match="Unknown logic signal"):
            lab.logic.capture_bit(line="unknown")


def test_single_pico_profile(monkeypatch):
    """One profile serves every job of one Pico, even without I2C target support."""
    profile = json.loads((ROOT / "profiles/pico.json").read_text(encoding="utf8"))
    device = profile["devices"]["bridge"]
    del device["port"], device["uid"]
    hello = SimPico().call("hello")
    for i2c in (True, False):
        answer = dict(hello, target_i2c=i2c)
        monkeypatch.setattr(SimPico, "_op_hello", lambda self, op, args: answer)
        provided = {}

        @contextmanager
        def opened(log, **options):
            with simulated_bridge(log, **options) as roles:
                provided.update(roles)
                yield roles

        with connect(profile, drivers={"pico": Driver(opened, False)}) as lab:
            assert set(profile["roles"]) == set(provided)
            assert lab.uart.query("PING") == "PONG"
            actions = (
                lambda: lab.i2c_device.set_register(0x10, 1),
                lambda: lab.faults.i2c_reply(register=0x10, data=b"1"),
                lambda: lab.faults.i2c_address_nack().__enter__(),
            )
            for action in actions:
                if i2c:
                    action()
                    continue
                with pytest.raises(RigError, match="I2CTarget required"):
                    action()


def test_report_keeps_each_check(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    (tmp_path / "events.jsonl").write_text("")
    data = json.loads((ROOT / "docs/tp_catalog.json").read_text(encoding="utf8"))[
        "cases"
    ][0]
    step = next(s for s in data["steps"] if "check" in s)
    data.update(nodeid="callback", steps=[step])
    (case / "case.json").write_text(json.dumps(data))
    checks = [
        dict(line=step["line"], actual=n, result=r)
        for n, r in [(0, "FAIL"), (16000, "PASS")]
    ]
    (case / "checks.json").write_text(json.dumps(dict(id=data["id"], checks=checks)))
    detail = tables(tmp_path)[1]
    assert [r[-2:] for r in detail[1:]] == [[0, "FAIL"], [16000, "PASS"]]
