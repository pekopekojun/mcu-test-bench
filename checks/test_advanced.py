import json
from unittest.mock import Mock

import pytest

from mtb.bench import RigError
from mtb import tp
from mtb.debug import Debug
from mtb.inspect_target import register
from mtb.signals import Traces
from mtb.wave import Wave


def test_delay():
    a = Wave([0, 1, 0, 0, 0, 1, 0, 0, 0], 1e6, "bit")
    b = Wave([0, 0, 1, 0, 0, 0, 0, 1, 0], 1e6, "bit")
    pair = Traces(dict(a=a, b=b))
    result = pair.measure_delay("a", "b", repeat=2)
    assert (result.count, result.mean_ns, result.std_ns, result.jitter_ns) == (
        2,
        1500,
        500,
        1000,
    )
    assert pair.measure_width("a").min_ns == 1000
    assert pair.measure_period("b").max_ns == 5000
    with pytest.raises(RigError):
        pair.measure_delay("a", "b", repeat=3)


def test_svd(tmp_path):
    f = tmp_path / "chip.svd"
    f.write_text(
        "<device><peripherals><peripheral><name>ABC</name><baseAddress>0x40000000</baseAddress><registers><register><name>VALUE</name><size>16</size><addressOffset>4</addressOffset></register></registers></peripheral></peripherals></device>"
    )
    chip = Mock()
    chip.read_memory.return_value = 4
    d = Debug(chip, Mock(), svd=f)
    assert d.read_register("ABC.VALUE") == 4
    chip.read_memory.assert_called_once_with(0x40000004, transfer_size=16)
    chip.read_memory_block8.return_value = [1, 2]
    assert d.read_block(0, 2) == bytes([1, 2])
    chip.read_core_register.return_value = 16
    assert d.wait_breakpoint(16, timeout_ms=100) == 16
    with pytest.raises(RigError):
        d.wait_breakpoint(32, timeout_ms=100)


def test_svd_derived(tmp_path):
    f = tmp_path / "chip.svd"
    reg = "<register><name>{}</name><addressOffset>{}</addressOffset>{}</register>"
    f.write_text(
        "<device><size>32</size><peripherals>"
        "<peripheral><name>U2</name><size>16</size><baseAddress>0x1000</baseAddress>"
        "<registers>"
        + reg.format("CR", 0, "")
        + reg.format("DR", 4, "<readAction>clear</readAction>")
        + reg.format("TX", 8, "<access>write-only</access>")
        + "</registers></peripheral>"
        '<peripheral derivedFrom="U2"><name>U3</name><baseAddress>0x2000</baseAddress></peripheral>'
        '<peripheral derivedFrom="U3"><name>U4</name><baseAddress>0x3000</baseAddress>'
        "<registers>" + reg.format("CR", 12, "") + "</registers></peripheral>"
        '<peripheral derivedFrom="B"><name>A</name><baseAddress>0</baseAddress></peripheral>'
        '<peripheral derivedFrom="A"><name>B</name><baseAddress>0</baseAddress></peripheral>'
        "</peripherals></device>"
    )
    assert register(f, "U2.CR") == (0x1000, 16)
    assert register(f, "U3.CR") == (0x2000, 16)
    assert register(f, "U4.CR") == (0x300C, 16)
    for bad in ("U3.DR", "U4.TX", "U3.NONE", "NONE.CR", "A.CR", "U2.CR.EN"):
        with pytest.raises(RigError):
            register(f, bad)


def test_endurance(tmp_path):
    def run(i, rng):
        assert i != 2

    with pytest.raises(AssertionError, match="1 failures"):
        tp.endurance(run, folder=tmp_path, iterations=4, stop_on_failure=False)
    records = [
        json.loads(s) for s in (tmp_path / "endurance.jsonl").read_text().splitlines()
    ]
    assert len(records) == 4 and records[-1]["failed"] == 1
    assert records[1]["error"]


def test_member_layout(tmp_path):
    import shutil
    import subprocess

    pytest.importorskip("elftools")
    from elftools.elf.elffile import ELFFile
    from mtb.inspect_target import member

    if not shutil.which("gcc"):
        pytest.skip("compiler unavailable")
    obj = tmp_path / "layout.o"
    subprocess.run(
        ["gcc", "-g", "-x", "c", "-c", "-o", str(obj), "-"],
        input=b"struct A {int i; unsigned short a[5];}; volatile struct A obj;",
        check=True,
    )
    with obj.open("rb") as f:
        elf = ELFFile(f)
        assert member(elf, "obj.a[2]", 0x2000, 16) == (0x2008, 16)
        with pytest.raises(ValueError):
            member(elf, "obj.a[5]", 0x2000, 16)
