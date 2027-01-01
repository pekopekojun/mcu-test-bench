import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from mtb.bench import RigError
from mtb import connect, debug


@pytest.mark.parametrize("driver", ["cmsisdap", "jlink"])
def test_usb_probe(driver, monkeypatch):
    cfg = json.loads(
        (Path(__file__).parents[1] / "profiles" / f"{driver}.json").read_text()
    )
    with pytest.raises(RigError, match="Replace"), connect(cfg, hardware=True):
        pytest.fail()
    cfg["devices"]["probe"].update(uid="123", target="cortex_m")
    probe = SimpleNamespace(unique_id="123")
    inventory = Mock(return_value=[probe, SimpleNamespace(unique_id="1234")])
    monkeypatch.setattr(debug, "probes", inventory)
    session = MagicMock()
    monkeypatch.setitem(
        sys.modules, "pyocd.core.session", SimpleNamespace(Session=session)
    )
    target = session.return_value.__enter__.return_value.target
    target.read_memory.return_value = 42
    with connect(cfg, hardware=True) as lab:
        inventory.assert_called_once_with(driver)
        assert session.call_args.args[0] is probe
        options = session.call_args.kwargs["options"]
        assert options["connect_mode"] == "attach"
        assert options["dap_protocol"] == "swd"
        assert not options["jlink.power"] and not options["auto_unlock"]
        assert lab.debug.read_memory(0x20000000, width=16) == 42
        target.read_memory.assert_called_once_with(0x20000000, transfer_size=16)
        target.reset.assert_not_called()
        lab.debug.reset()
        target.reset.assert_called_once()
    session.return_value.__exit__.assert_called_once()
    for devices in ([], [probe, probe]):
        inventory.return_value = devices
        with pytest.raises(RigError, match="Expected one"), connect(cfg, hardware=True):
            pytest.fail()
    assert session.call_count == 1


def test_bad_reads():
    target = Mock()
    probe = debug.Debug(target, lambda _: None)
    for addr, bits in ((-1, 8), (1, 16), (2, 32), (4, 64), (2**32, 8)):
        with pytest.raises(ValueError):
            probe.read_memory(addr, width=bits)
    with pytest.raises(RigError, match="elf"):
        probe.read_variable("x")
    target.read_memory.assert_not_called()


@pytest.mark.parametrize("bits", [8, 16, 32])
def test_signed_read(bits, monkeypatch):
    target = Mock()
    target.read_memory.return_value = (1 << bits) - 1
    probe = debug.Debug(target, lambda _: None, "app.elf")
    monkeypatch.setattr(debug, "symbol", lambda path, name: (0x20000000, bits))
    assert probe.read_variable("x", signed=True) == -1
    assert probe.read_variable("x") == 2**bits - 1
    target.read_memory.assert_called_with(0x20000000, transfer_size=bits)


def test_elf_symbol(tmp_path):
    pytest.importorskip("elftools")
    import struct

    # Minimal linked Arm ELF32: null, strings, .symtab, allocated .data.
    names = b"\0.strtab\0.symtab\0.data\0uart_error\0"
    header = struct.pack(
        "<16sHHIIIIIHHHHHH",
        b"\x7fELF\x01\x01\x01",
        2,
        40,
        1,
        0,
        0,
        52,
        0,
        52,
        0,
        0,
        40,
        4,
        1,
    )
    sym = bytes(16) + struct.pack(
        "<IIIBBH", names.index(b"uart_error"), 0x20000000, 2, 0x11, 0, 3
    )
    off = 52 + 4 * 40
    sections = bytes(40) + struct.pack("<10I", 1, 3, 0, 0, off, len(names), 0, 0, 1, 0)
    sections += struct.pack("<10I", 9, 2, 0, 0, off + len(names), len(sym), 1, 1, 1, 16)
    sections += struct.pack(
        "<10I", 17, 1, 3, 0x20000000, off + len(names) + len(sym), 2, 0, 0, 1, 0
    )
    path = tmp_path / "dut.elf"
    path.write_bytes(header + sections + names + sym + bytes(2))
    assert debug.symbol(path, "uart_error") == (0x20000000, 16)
    with pytest.raises(RigError, match="Missing"):
        debug.symbol(path, "unknown")
