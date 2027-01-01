"""Read-only queries for an already configured RIGOL DHO800/900. No stimulus."""

import argparse
import json
import math
from contextlib import closing


def read_scope(dev, channel):
    if channel not in (1, 2, 3, 4):
        raise ValueError("CH1..CH4 only. Verify availability on your model.")
    ident = dev.query("*IDN?").strip()
    fields = ident.upper().split(",")
    if (
        len(fields) < 2
        or "RIGOL" not in fields[0]
        or not fields[1].strip().startswith(("DHO8", "DHO9"))
    ):
        raise ValueError(f"Check instrument model: {ident}")

    def read(item):
        value = float(dev.query(f":MEASure:ITEM? {item},CHANnel{channel}"))
        if not math.isfinite(value) or abs(value) >= 1e30:
            raise RuntimeError(f"Invalid scope reading for {item}: {value}")
        return value

    hz = read("FREQuency")
    duty = read("PDUTy")
    if hz <= 0 or not 0 <= duty <= 100:
        raise RuntimeError(f"Check readings {hz}, {duty}")
    return {"idn": ident, "channel": channel, "frequency_hz": hz, "pduty_raw": duty}


def main():
    import pyvisa

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("resource", help="Explicit VISA resource address")
    p.add_argument("--backend", default="", help="Default: installed VISA, or use @py")
    p.add_argument("--channel", type=int, default=1)
    args = p.parse_args()
    with closing(pyvisa.ResourceManager(args.backend)) as rm:
        with closing(rm.open_resource(args.resource)) as dev:
            dev.timeout = 3000
            dev.write_termination = "\n"
            dev.read_termination = "\n"
            print(json.dumps(read_scope(dev, args.channel), ensure_ascii=False))


if __name__ == "__main__":
    main()
