"""Export the Solo boards using KiCad 10 CLI. Only R1..R22 are populated by JLCPCB."""

import csv
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
REFS = ["R" + str(i) for i in range(1, 23)]


def run(*args):
    subprocess.run(["kicad-cli", *args], check=True, cwd=ROOT)


def export(name, tmp):
    job = tmp / name
    job.mkdir()
    pcb = ROOT / name / (name + ".kicad_pcb")
    run(
        "sch",
        "erc",
        "--exit-code-violations",
        "-o",
        tmp / (name + ".erc"),
        pcb.with_suffix(".kicad_sch"),
    )
    run(
        "pcb",
        "drc",
        "--schematic-parity",
        "--refill-zones",
        "--exit-code-violations",
        "-o",
        tmp / (name + ".drc"),
        pcb,
    )
    layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,Edge.Cuts"
    if name == "base":
        layers += ",F.Paste"
    run(
        "pcb",
        "export",
        "gerbers",
        "--layers",
        layers,
        "--use-drill-file-origin",
        "--check-zones",
        "-o",
        job,
        pcb,
    )
    run(
        "pcb",
        "export",
        "drill",
        *(["--excellon-separate-th"] if name == "base" else []),
        "--drill-origin",
        "plot",
        "-o",
        job,
        pcb,
    )
    files = [p for p in sorted(job.iterdir()) if p.suffix != ".gbrjob"]
    drills = list(job.glob("*.drl"))
    assert len(files) == len(layers.split(",")) + len(drills)
    assert len(drills) == (2 if name == "base" else 1), drills
    if name == "base":
        npth = next(job.glob("*-NPTH.drl")).read_text()
        assert "C3.200" in npth and len(re.findall("^X", npth, re.M)) == 4
    with ZipFile(tmp / (name + "_Gerber.zip"), "w", ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.name)
    if name == "panel":
        return
    run(
        "pcb",
        "export",
        "pos",
        "--format",
        "csv",
        "--units",
        "mm",
        "--smd-only",
        "--exclude-dnp",
        "--use-drill-file-origin",
        "-o",
        tmp / "pos.csv",
        pcb,
    )
    with (tmp / "pos.csv").open() as f:
        parts = list(csv.DictReader(f))
    assert sorted(r["Ref"] for r in parts) == sorted(REFS)
    with pcb.with_suffix(".csv").open() as f:
        pads = list(csv.DictReader(f))
    paste = next(job.glob("*.gtp")).read_text()
    assert "%FSLAX46Y46*%" in paste and "%MOMM*%" in paste
    flashes = re.findall(r"X(-?\d+)Y(-?\d+)D03", paste)
    actual = sorted((int(x), int(y)) for x, y in flashes)
    expected = sorted(
        (round(float(p["X_mm"]) * 1e6), round((99 - float(p["Y_mm"])) * 1e6))
        for p in pads
        if p["Ref"] in REFS
    )
    assert len(actual) == 44 and actual == expected
    with (tmp / "base_CPL.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in parts:
            assert (
                r["Val"]
                == (
                    "33R"
                    if r["Ref"] in REFS[:3]
                    else "330R"
                    if r["Ref"] in REFS[4:19]
                    else "0R"
                )
                and r["Side"] == "top"
                and float(r["Rot"]) == 0
            )
            pair = [p for p in pads if p["Ref"] == r["Ref"]]
            assert len(pair) == 2 and pair[0]["Y_mm"] == pair[1]["Y_mm"]
            x, y = float(r["PosX"]), float(r["PosY"])
            assert abs(x - sum(float(p["X_mm"]) for p in pair) / 2) < 0.001
            assert abs(y + float(pair[0]["Y_mm"]) - 99) < 0.001
            writer.writerow([r["Ref"], f"{x:.3f}mm", f"{y:.3f}mm", "Top", "0"])
    with (tmp / "base_BOM.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "Comment",
                "Designator",
                "Footprint",
                "LCSC Part #",
                "Manufacturer Part Number",
            ]
        )
        writer.writerow(["33R", ",".join(REFS[:3]), "0603", "C23140", "0603WAF330JT5E"])
        writer.writerow(
            ["330R", ",".join(REFS[4:19]), "0603", "C23138", "0603WAF3300T5E"]
        )
        writer.writerow(
            ["0R", ",".join(REFS[3:4] + REFS[19:]), "0603", "C21189", "0603WAF0000T5E"]
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    subprocess.run([sys.executable, ROOT / "verify.py"], check=True)
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        for board in ("base", "panel"):
            export(board, tmp)
        for filename in [
            "base_BOM.csv",
            "base_CPL.csv",
            "base_Gerber.zip",
            "panel_Gerber.zip",
        ]:
            (OUT / filename).write_bytes((tmp / filename).read_bytes())
