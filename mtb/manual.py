"""Single-owner instrument session shared by manual checks and GUI tests."""

import json
from contextlib import ExitStack
from pathlib import Path

from .limits import valid_spi, valid_uart, MAX_SPI_BYTES, MAX_UART_CHARS
from .bench import RigError

from . import connect
from .pico_io import ANALOG, DIGITAL
from .plan import configure


def load_profile(path, hardware):
    profile = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return configure(profile, None, hardware, False)[0]


class InputError(ValueError):
    """Rejected before any instrument access. Connections and outputs are unaffected."""


def number(text, label, low, high, kind=float):
    try:
        value = kind(text)
    except ValueError:
        raise InputError(
            f"{label}: 数値を確認してください（入力値 {text!r}）"
        ) from None
    if not low <= value <= high:  # also rejects nan
        raise InputError(
            f"{label}: {low:g}～{high:g} で指定してください（入力値 {text}）"
        )
    return value


class Session:
    def __init__(self):
        self.connections = ExitStack()
        self.outputs = {}
        self.lab = None

    def open(self, profile, hardware, log):
        if self.lab is not None:
            raise RigError("Disconnect first")
        self.lab = self.connections.enter_context(
            connect(profile, hardware=hardware, log=log)
        )
        return "接続しました"

    def off(self, role):
        output = self.outputs.get(role)
        if output is not None:
            output.close()
            del self.outputs[role]
        return f"{role.upper()} OFF"

    def close(self):
        # Close both outputs even when stopping the first one raises.
        try:
            with ExitStack() as cleanup:
                cleanup.callback(self.connections.close)
                for role in self.outputs:
                    cleanup.callback(self.off, role)
        finally:
            self.lab = None
            self.outputs.clear()
        return "切断しました"

    def parse(self, op, values):
        """Check manual entries without touching an instrument."""
        if self.lab is None:
            raise RigError("Connect first")
        if op in ("square", "dc"):
            limit = self.lab.awg.max_v
            if op == "dc":
                return [number(values[0], "電圧 (V)", 0, limit)]
            result = [
                number(values[0], "周波数 (Hz)", 1, 1e6),
                number(values[1], "Duty (%)", 1, 99),
                number(values[2], "Low (V)", 0, limit),
                number(values[3], "High (V)", 0, limit),
            ]
            if result[3] <= result[2]:
                raise InputError("High は Low より高くしてください")
            return result
        if op == "supply":
            power = self.lab.power
            return [
                number(values[0], "電圧 (V)", 0.01, power.max_v),
                number(values[1], "電流制限 (A)", 0.001, power.max_a),
            ]
        if op == "logic":
            lines = [number(v, "入力番号", 0, 15, int) for v in values[0].split(",")]
            if len(set(lines)) != len(lines):
                raise InputError("入力番号が重複しています")
            return [lines]
        if op in ("adc", "gpio"):
            pin = number(values[0], "GP 番号", 0, 28, int)
            allowed = ANALOG if op == "adc" else DIGITAL
            if pin not in allowed:
                raise InputError(
                    f"GP 番号: {', '.join(map(str, allowed))} から選択してください"
                )
            return [pin]
        if op == "uart":
            text = values[0]
            if not valid_uart(text):
                raise InputError(
                    f"コマンド: 表示可能な ASCII 文字を1～{MAX_UART_CHARS}文字で入力してください"
                )
            return [text]
        if op == "spi":
            try:
                data = bytes.fromhex(values[0])
            except ValueError:
                raise InputError(
                    "送信データ: 16進数で入力してください。例 A5 5A"
                ) from None
            if not valid_spi(data):
                raise InputError(
                    f"送信データ: 1～{MAX_SPI_BYTES}バイトで入力してください"
                )
            return [data]
        return list(values)

    def run(self, op, values):
        if op == "close":
            return self.close()
        if self.lab is None:
            raise RigError("Connect first")
        lab = self.lab
        values = self.parse(op, values)
        if op in ("square", "dc", "supply"):
            role = "power" if op == "supply" else "awg"
            if role in self.outputs:
                raise RigError("設定変更前に出力を OFF にしてください")
            if op == "supply":
                ctx = lab.power.supply(voltage_v=values[0], current_limit_a=values[1])
            elif op == "square":
                hz, duty, low, high = values
                ctx = lab.awg.square(
                    frequency_hz=hz, duty_percent=duty, low_v=low, high_v=high
                )
            else:
                ctx = lab.awg.dc(voltage_v=values[0])
            stack = ExitStack()
            stack.enter_context(ctx)
            self.outputs[role] = stack
            return f"{role.upper()} ON"
        if op in ("awg_off", "power_off"):
            return self.off(op.split("_")[0])
        if op == "measure":
            if hasattr(lab.power, "read_output"):
                v, a = lab.power.read_output()
                return f"{v:.4f} V    {a:.4f} A"
            return f"{lab.power.measure_voltage_v():.4f} V"
        if op == "dho_current":
            frequency, duty = lab.scope.read_current()
            return f"CH{lab.scope.channel}   {frequency:g} Hz   PDUTy (raw) {duty:g}"
        if op == "scope":
            return lab.scope.capture()
        if op == "logic":
            return lab.logic.capture(signals=values[0])
        if op == "adc":
            return f"{lab.adc.read_voltage(values[0]):.4f} V"
        if op == "gpio":
            return f"GP{values[0]} = {lab.gpio.read(values[0])}"
        if op == "uart":
            return lab.uart.query(values[0])
        if op == "spi":
            return lab.spi.transfer(values[0]).hex(" ").upper()
        if op == "debug":
            return f"CPUID = 0x{lab.debug.read_memory(0xE000ED00):08X}"
        raise ValueError(op)
