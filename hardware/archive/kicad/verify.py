"""Check exported placement tables for the R0 board pair."""

import csv
from collections import Counter
from pathlib import Path


def read(board):
    with (Path(__file__).parent / board / (board + ".csv")).open() as f:
        rows = list(csv.DictReader(f))
    counts = Counter(row["Net"] for row in rows)
    assert all(n >= 2 for n in counts.values())
    return {(r["Ref"], int(r["Pin"])): r for r in rows}


base, panel = read("base"), read("panel")
for ref, grounds in [("J1", 16), ("J6", 14)]:
    signals = []
    for i in range(1, 41):
        a, b = base[ref, i], panel[ref, i]
        assert a["Side"] == "F" and b["Side"] == "B"
        assert a["Net"] == b["Net"] != "NC"
        for k, offset in [("X_mm", 3.048), ("Y_mm", 55.118)]:
            assert abs(float(a[k]) - float(b[k]) - offset) < 0.001
        signals.append(a["Net"])
    assert signals.count("GND") == grounds and len(set(signals)) == 41 - grounds
for i, pin in enumerate([31, 32, 34], 1):
    assert base["J2", pin]["Net"] == panel["JM", i + 1]["Net"] == "M" + str(i)
print("80 contacts and 3 ADC channels OK")
