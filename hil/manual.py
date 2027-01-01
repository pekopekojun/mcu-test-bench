"""Single-owner instrument session shared by manual checks and GUI tests."""

import json
from contextlib import ExitStack
from pathlib import Path

from bench import RigError

from . import connect
from .plan import configure


def load_profile(path, hardware):
    profile = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return configure(profile, None, hardware, False)[0]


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

    def run(self, op, values):
        if op == "close":
            return self.close()
        if self.lab is None:
            raise RigError("Connect first")
        lab = self.lab
        if op in ("square", "dc", "supply"):
            role = "power" if op == "supply" else "awg"
            if role in self.outputs:
                raise RigError("設定変更前に出力を OFF にしてください")
            if op == "supply":
                ctx = lab.power.supply(
                    voltage_v=float(values[0]), current_limit_a=float(values[1])
                )
            elif op == "square":
                hz, duty, low, high = map(float, values)
                ctx = lab.awg.square(
                    frequency_hz=hz, duty_percent=duty, low_v=low, high_v=high
                )
            else:
                ctx = lab.awg.dc(voltage_v=float(values[0]))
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
        if op == "scope":
            return lab.scope.capture()
        if op == "logic":
            return lab.logic.capture(signals=[int(x) for x in values[0].split(",")])
        if op == "adc":
            return f"{lab.adc.read_voltage(int(values[0])):.4f} V"
        if op == "gpio":
            return f"GP{values[0]} = {lab.gpio.read(int(values[0]))}"
        if op == "uart":
            return lab.uart.query(values[0])
        if op == "spi":
            return lab.spi.transfer(bytes.fromhex(values[0])).hex(" ").upper()
        if op == "debug":
            return f"CPUID = 0x{lab.debug.read_memory(0xE000ED00):08X}"
        raise ValueError(op)
