"""Exercise the pinned DFP reader and simulate only target access and flash loader."""

import struct
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from mtb.bench import RigError
from mtb.debug import Debug
from mtb.flash import program, selected_pack

pytest.importorskip("pyocd")


def test_explicit_pack_wins_and_is_scoped(tmp_path):
    from pyocd.target import TARGET

    pack = tmp_path / "fixture.pack"
    with ZipFile(pack, "w") as z:
        z.writestr(
            "Vendor.Example.pdsc",
            """<package schemaVersion="1.7.1">
          <name>Example</name><vendor>Vendor</vendor>
          <releases><release version="1.0.0"/></releases>
          <devices><family Dfamily="Demo" Dvendor="Vendor:123">
          <device Dname="cortex_m"><processor Dcore="Cortex-M4" Dendian="Little-endian"/>
          <memory id="IRAM1" start="0x20000000" size="0x1000" access="rw"/>
          </device></family></devices></package>""",
        )
    original = TARGET["cortex_m"]
    with selected_pack(pack, "cortex_m", Mock()) as custom:
        assert TARGET["cortex_m"] is custom and custom is not original
    assert TARGET["cortex_m"] is original
    with (
        pytest.raises(RigError, match="matching"),
        selected_pack(pack, "other", Mock()),
    ):
        pytest.fail()


def elf_image():
    header = struct.pack(
        "<16sHHIIIIIHHHHHH",
        b"\x7fELF\x01\x01\x01",
        2,
        40,
        1,
        0x8000001,
        52,
        0,
        0,
        52,
        32,
        1,
        0,
        0,
        0,
    )
    segment = struct.pack("<8I", 1, 84, 0x08000000, 0x08000000, 4, 4, 5, 4)
    return header + segment + b"TEST"


@pytest.mark.parametrize(
    "fault", ["ok", "no-pack", "bad-id", "no-algo", "ram", "verify", "outside"]
)
def test_program(monkeypatch, tmp_path, fault):
    path = tmp_path / "test.axf"
    path.write_bytes(elf_image())

    class Chip:
        selected_core = SimpleNamespace(node_name="core")
        memory_map = Mock()
        read_memory = Mock(return_value=0 if fault == "bad-id" else 0x4123)
        halt = Mock()
        reset_and_halt = Mock()
        read_memory_block8 = Mock(
            return_value=b"FAIL" if fault == "verify" else b"TEST"
        )
        resume = Mock()

    chip = Chip()
    chip.memory_map.get_region_for_address.side_effect = lambda addr, core: (
        None
        if fault == "outside"
        else SimpleNamespace(
            is_flash=fault != "ram",
            flm=None if fault == "no-algo" else object(),
            flash=object(),
            end=0x0800FFFF,
        )
    )
    session = SimpleNamespace(target=chip)
    loader = Mock()
    monkeypatch.setattr("pyocd.flash.loader.MemoryLoader", loader)
    args = (
        session,
        None if fault == "no-pack" else Chip,
        path,
        dict(address="0x40000000", mask="0xfff", value="0x123"),
        Mock(),
    )
    if fault == "ok":
        program(*args)
        loader.assert_called_once_with(
            session, chip_erase="sector", keep_unwritten=True, trust_crc=False
        )
        loader.return_value.add_data.assert_called_once_with(0x08000000, list(b"TEST"))
        chip.resume.assert_called_once()
    else:
        with pytest.raises(RigError):
            program(*args)
        chip.resume.assert_not_called()
    if fault in ("ok", "verify"):
        loader.return_value.commit.assert_called_once()
        chip.read_memory_block8.assert_called_once_with(0x08000000, 4)
    else:
        loader.assert_not_called()
        chip.halt.assert_not_called()


def test_ram_write_and_halt(monkeypatch):
    target = Mock()
    debug = Debug(target, Mock(), "dut.elf")
    monkeypatch.setattr("mtb.debug.symbol", lambda path, name: (0x20000000, 16))
    region = target.memory_map.get_region_for_address.return_value
    region.end = 0x20000003
    region.is_ram = False
    with pytest.raises(RigError):
        debug.write_variable("request", 1)
    region.is_ram = True
    with pytest.raises(ValueError):
        debug.write_variable("request", 65536)
    target.write_memory.assert_not_called()
    debug.halt()
    debug.write_variable("request", -2, signed=True)
    debug.resume()
    target.write_memory.assert_called_once_with(0x20000000, 65534, transfer_size=16)
    target.flush.assert_called_once()
    with pytest.raises(RigError):
        debug.flash()
