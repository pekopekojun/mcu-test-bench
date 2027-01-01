import ast
from pathlib import Path
import pytest
from mtb import pico_io
from mtb.limits import valid_spi, valid_uart


def test_firmware_pins():
    firmware = Path(__file__).resolve().parents[1] / "pico/main.py"
    nodes = ast.parse(firmware.read_text(encoding="utf-8")).body
    for name in ("DIGITAL", "BANK", "ANALOG"):
        values = [
            ast.literal_eval(node.value)
            for node in nodes
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name) and target.id == name
        ]
        assert values == [getattr(pico_io, name)], name


@pytest.mark.parametrize("size,ok", [(0, False), (1, True), (64, True), (65, False)])
def test_frames(size, ok):
    assert valid_uart("A" * size) is ok
    assert valid_spi(bytes(size)) is ok


def test_uart_characters():
    assert not valid_uart("送信")
    assert not valid_uart("A\n")
