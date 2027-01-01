"""SPI design comparison. Python 3.12, numpy, scipy. No hardware access."""

import csv
import re
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

ROOT = Path(__file__).resolve().parents[1]


def geometry(board):
    data = (ROOT / board / (board + ".kicad_pcb")).read_text()
    names = dict(re.findall(r'^\(net (\d+) "([^"]+)"', data, re.M))
    tracks = []
    for a, b, c, d, w, side, n in re.findall(
        r"^\(segment\(start (\S+) ([\d.]+)\)\(end (\S+) ([\d.]+)\)"
        r'\(width ([\d.]+)\)\(layer "(.*?)"\)\(net (\d+)\)',
        data,
        re.M,
    ):
        tracks.append(
            (
                complex(float(a), float(b)),
                complex(float(c), float(d)),
                float(w),
                side,
                names[n],
            )
        )
    assert len(tracks) == data.count("(segment(") > 0, "check KiCad format"

    def length(net):
        return sum(abs(q - p) for p, q, _, _, n in tracks if n == net)

    print(
        board,
        "SCK mm",
        round(length("S2") + length("MCU_S2"), 3),
        "D5 mm",
        round(length("D5"), 3),
    )
    if board == "panel":
        return length("S2"), length("D5")
    ground = [
        complex(float(x), float(y))
        for x, y, n in re.findall(
            r"^\(via \(at (\S+) ([\d.]+)\).*?\(net (\d+)\)", data, re.M
        )
        if names[n] == "GND"
    ]
    with (ROOT / "base/base.csv").open() as f:
        pads = {
            (r["Ref"], r["Pin"]): complex(
                round(float(r["X_mm"]) + 20, 4), round(float(r["Y_mm"]) + 20, 4)
            )
            for r in csv.DictReader(f)
        }
    print(
        "Nearest GND via to JP-L pin 4 mm",
        round(min(abs(pads["JPL", "4"] - v) for v in ground), 3),
    )
    for source, neighbor in [
        ("D5", n) for n in ["D4", "D6", "S2", "M1", "M2", "M3"]
    ] + [("D4", "D0"), ("D6", "D7"), ("D6", "X1")]:
        close = 0
        for p, q, w, l, n in tracks:
            if n != source:
                continue
            for x, y, w2, l2, n2 in tracks:
                if l2 != l or n2 != neighbor:
                    continue
                u, v = sorted(
                    [(z - p) * abs(q - p) / (q - p) for z in (x, y)],
                    key=lambda z: z.real,
                )
                if abs(u.imag - v.imag) < 1e-6 and abs(u.imag) - (w + w2) / 2 < 0.4:
                    close += max(0, min(abs(q - p), v.real) - max(0, u.real))
        print(source, "vs", neighbor, "parallel mm at gap <0.4 mm", round(close, 3))
    # D5 on BASE is a single chain between J4B and J6, touched at JPL.
    edges = [(p, q) for p, q, _, _, n in tracks if n == "D5"]
    node = pads["J4B", "5"]
    first = 0
    while node != pads["JPL", "3"]:
        links = [e for e in edges if node in e]
        assert len(links) == 1
        p, q = links[0]
        edges.remove(links[0])
        first += abs(q - p)
        node = q if node == p else p
    front = sum(abs(q - p) for p, q, _, l, n in tracks if n == "S2" and l == "F.Cu")
    return length("MCU_S2"), front, length("S2") - front, first, length("D5") - first


def section(gap, er=4.2, step=0.01, height=0.1):
    # 2D electrostatics, dimensions mm, unit length. Finite volume mesh.
    # Bottom plane 0 V, open approximation at other edges (zero normal flux).
    nx, ny = round((gap + 2.3) / step) + 1, round(1.2 / step) + 1
    ids = np.arange(nx * ny).reshape(ny, nx)
    x = np.arange(nx) * step
    y = np.arange(ny)[:, None] * step

    def strip(left):
        return (
            (x >= left - 1e-8)
            & (x <= left + 0.15 + 1e-8)
            & (y >= height - 1e-8)
            & (y <= height + 0.035 + 1e-8)
        )

    left, right = strip(1), strip(1.15 + gap)
    free = ~(left | right | (y == 0))
    eps = np.where(y < height - 1e-8, er, 1.0)
    a = np.r_[ids[:-1].ravel(), ids[:, :-1].ravel()]
    b = np.r_[ids[1:].ravel(), ids[:, 1:].ravel()]
    ex = np.where(abs(y - height) < 1e-8, (er + 1) / 2, eps)
    weights = np.r_[np.repeat(eps[:-1], nx), np.repeat(ex, nx - 1)]
    matrix = coo_matrix(
        (
            np.r_[weights, weights, -weights, -weights],
            (np.r_[a, b, a, b], np.r_[a, b, b, a]),
        )
    ).tocsr()
    voltage = left.astype(float).ravel()
    i = ids[free]
    voltage[i] = spsolve(matrix[i][:, i], -(matrix @ voltage)[i])
    charge = (matrix @ voltage).reshape(ids.shape) * 8.8541878128
    return charge[left].sum(), -charge[right].sum()  # pF/m


def line(mm, impedance, speed, load, omega):
    # Return input admittance and Vout/Vin of a lossless transmission line.
    phase = omega * mm / speed
    c, s = np.cos(phase), 1j * np.sin(phase)
    h = 1 / (c + impedance * s * load)
    return (s / impedance + c * load) * h, h


def sweep():
    lead, to_jp, to_j1, to_logic, to_j6 = geometry("base")
    to_js, to_jl = geometry("panel")
    for gap in [0.21, 0.36, 0.72, 0.93, 1.12]:
        print(
            "gap mm", gap, "C11 and |C12| pF/m", np.round(section(gap, step=0.005), 3)
        )
    # Assumptions: mm/ns, pF, ohms, ns. No input clamps or package parasitics.
    dt = 0.01
    t = np.arange(16384) * dt
    omega = 2 * np.pi * np.fft.rfftfreq(len(t), dt)

    def pcb(length, load):
        return line(length, 55, 170, load, omega)

    # 10 pF observation load and 2 pF unused header.
    monitor = (
        pcb(to_logic, 1j * omega * 0.010)[0] + pcb(to_j6 + to_jl, 1j * omega * 0.002)[0]
    )
    with (ROOT / "analysis/sweep.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(
            [
                "cable_mm",
                "rise_10_90_ns",
                "driver_ohm",
                "R2_ohm",
                "JP_L_ohm",
                "peak_V",
                "min_after_first_80pct_V",
                "rise_at_DUT_ns",
                "crossings_50pct",
            ]
        )
        for cable in [0, 50, 100, 200, 300]:
            load, hc = line(cable, 100, 200, 1j * omega * 0.005, omega)
            tail, ht = pcb(to_j1 + to_js, load)
            for jumper in ["open", 0, 100]:
                branch = 0 if jumper == "open" else monitor / (1 + jumper * monitor)
                mid, hm = pcb(to_jp, tail + branch)
                for r in [0, 22, 33, 47]:
                    source, hs = pcb(lead, mid / (1 + r * mid))
                    for rd in [15, 30, 45]:
                        h = hc * ht * hm * hs / ((1 + r * mid) * (1 + rd * source))
                        for rise in [0.5, 1, 2, 5]:
                            pulse = np.exp(-0.5 * ((t - 12) / (rise / 2.5631)) ** 2)
                            step = (
                                np.cumsum(np.fft.irfft(np.fft.rfft(pulse) * h))
                                * 3.3
                                / pulse.sum()
                            )
                            window = step[:6000]
                            start = np.flatnonzero(window >= 2.64)[0]
                            out.writerow(
                                [
                                    cable,
                                    rise,
                                    rd,
                                    r,
                                    jumper,
                                    round(max(window), 3),
                                    round(min(window[start:]), 3),
                                    round(
                                        dt
                                        * (
                                            np.argmax(window >= 2.97)
                                            - np.argmax(window >= 0.33)
                                        ),
                                        3,
                                    ),
                                    int(np.count_nonzero(np.diff(window > 1.65))),
                                ]
                            )


if __name__ == "__main__":
    sweep()
