"""Check exported placement tables for the Solo board pair."""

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
        for k, offset in [("X_mm", 0.0), ("Y_mm", 54.102)]:
            assert abs(float(a[k]) - float(b[k]) - offset) < 0.001
        signals.append(a["Net"])
    assert signals.count("GND") == grounds and len(set(signals)) == 41 - grounds
for i, pin in enumerate([31, 32, 34], 1):
    assert base["J2", pin]["Net"] == "MCU_M" + str(i)
    assert panel["JM", i + 1]["Net"] == "M" + str(i)
print("80 contacts and 3 ADC channels OK")
expected = """U1 U2 GND GP2 GP3 I1 I2 GND NC NC U3 GP9 GND T1 T2 Q1 Q2 GND Q3 Q4
S4 S1 GND S2 S3 X1 X2 GND X3 NC M1 M2 GND M3 NC PICO_3V3 NC GND NC VBUS""".split()
series = "S1 S2 S3 S4 U1 U2 U3 T1 T2 GP9 GP2 GP3 Q1 Q2 Q3 Q4 X1 X2 X3 M1 M2 M3".split()
for i, name in enumerate(series, 1):
    assert {base["R" + str(i), j]["Net"] for j in (1, 2)} == {name, "MCU_" + name}
for i in (1, 2):
    assert [base["R" + str(22 + i), j]["Net"] for j in (1, 2)] == [
        "PICO_3V3",
        "I" + str(i),
    ]
for i in (1, 2, 3):
    assert [base["C" + str(i), j]["Net"] for j in (1, 2)] == ["MCU_M" + str(i), "GND"]
for i, signal in enumerate(expected, 1):
    if signal in series:
        signal = "MCU_" + signal
    assert base["J2", i]["Net"] == signal
assert set(r for r, _ in base) == {"R" + str(i) for i in range(1, 25)} | {
    "C1",
    "C2",
    "C3",
} | set("J1 J2 J4A J4B J5 J6 SG1 JPL JPM1 JPM2 JPM3 F1 JP5 J7".split())
for i, name in enumerate(["T3", "P1", "P2"], 1):
    assert [base["JPM" + str(i), j]["Net"] for j in range(1, 5)] == [
        name,
        expected[[11, 3, 4][i - 1]],
        "DIO" + str(i),
        "D" + str(i),
    ]
print("Single Pico and JP-M OK")
for pin, net in enumerate(["AUX5", "GND"], 1):
    a, b = base["J7", pin], panel["J7", pin]
    assert a["Net"] == b["Net"] == panel["J8", pin]["Net"] == net
    assert a["Side"] == "F" and b["Side"] == "B"
    assert a["X_mm"] == b["X_mm"]
    assert abs(float(a["Y_mm"]) - float(b["Y_mm"]) - 54.102) < 0.001
assert base["F1", 1]["Net"] == base["J2", 40]["Net"] == "VBUS"
assert base["F1", 2]["Net"] == base["JP5", 1]["Net"] == "FUSED"
assert base["JP5", 2]["Net"] == "AUX5"
print("USB VBUS to J8 via F1, JP5 and J7 OK")
