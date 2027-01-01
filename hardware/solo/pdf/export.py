"""Render the Solo review PDFs with KiCad CLI 10 and PyMuPDF 1.26."""

import subprocess
import tempfile
from pathlib import Path
import fitz

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
NAVY = (0.06, 0.18, 0.25)
TEAL = (0.02, 0.40, 0.40)
LIGHT = (0.89, 0.94, 0.94)
MM = 72 / 25.4


def text(p, x, y, s, z=12, color=NAVY, face="helv"):
    p.insert_text((x, y), s, fontsize=z, color=color, fontname=face)


def page(doc, board, kind, sub, foot, w=1191, h=842):
    p = doc.new_page(width=w, height=h)
    name = "共通基板" if board == "base" else "手配線基板"
    p.draw_rect((0, 0, w, 8), fill=TEAL, color=None)
    text(p, 32, 34, "MTB BASE" if board == "base" else "MTB BREAKOUT", 13, TEAL, "hebo")
    text(p, 32, 70, name + "　" + kind, 24, NAVY, "japan")
    text(p, w - 296, 63, sub, 14, TEAL, "hebo")
    p.draw_line((32, h - 49), (w - 32, h - 49), color=TEAL)
    text(p, 32, h - 24, foot, 12, NAVY, "japan")
    text(p, w - 68, h - 24, "%02d" % len(doc), 14, TEAL, "hebo")
    return p


def plot(file, board, mode, *args):
    subprocess.run(
        [
            "kicad-cli",
            mode,
            "export",
            "pdf",
            *args,
            "-o",
            str(file),
            str(ROOT / board / (board + ".kicad_" + mode)),
        ],
        check=True,
    )


def schematics(doc, k, path):
    # Keep the complete KiCad drawing sheet, including its title block.
    plot(path, k, "sch", "--exclude-pdf-property-popups", "--no-background-color")
    with fitz.open(path) as src:
        doc.insert_pdf(src)


def boards(doc, k, path):
    height = 99 if k == "base" else 50
    layers = [
        ("F.Mask,F.Silkscreen", "部品面とパッド", "TOP   /   SILK + MASK"),
        ("F.Cu", "表面配線", "L1   /   F.Cu"),
        ("In1.Cu", "内層１　ＧＮＤ", "L2   /   In1.Cu"),
        ("In2.Cu", "内層２　ＧＮＤ", "L3   /   In2.Cu"),
        ("B.Cu", "裏面配線", "L4   /   B.Cu"),
    ]
    for layer, jp, en in layers:
        args = [
            "--mode-single",
            "--layers",
            layer + ",Edge.Cuts",
            "--check-zones",
            "--drill-shape-opt",
            "2",
        ]
        if layer.startswith("F.Mask"):
            args += ["--black-and-white"]
        plot(path, k, "pcb", *args)
        src = fitz.open(path)
        w, h = (842, 1000) if k == "base" else (1191, 800)
        p = page(
            doc,
            k,
            jp,
            en,
            "全層とも表面から透視。裏面は反転なし。拡大表示のため原寸印刷・製造には使用しない。",
            w,
            h,
        )
        text(
            p,
            32,
            99,
            "99 x %d mm     /     4 layers     /     1.6 mm" % height,
            13,
            TEAL,
        )
        p.show_pdf_page(
            fitz.Rect(27, 113, w - 27, h - 58),
            src,
            0,
            clip=fitz.Rect(19 * MM, 19 * MM, 120 * MM, (21 + height) * MM),
        )
        src.close()


with tempfile.TemporaryDirectory() as tmp:
    for label, fn in [("Schematics", schematics), ("PCB", boards)]:
        doc = fitz.open()
        toc = []
        for k in ["base", "panel"]:
            toc.append([1, ("共通基板" if k == "base" else "手配線基板"), len(doc) + 1])
            fn(doc, k, Path(tmp) / (k + ".pdf"))
        doc.set_toc(toc)
        doc.set_metadata(
            {
                "title": "MCU Test Bench Solo | " + label,
                "creator": "KiCad CLI / PyMuPDF",
            }
        )
        doc.subset_fonts()
        doc.save(OUT / ("MTB_Solo_" + label + ".pdf"), garbage=4, deflate=True)
        doc.close()
