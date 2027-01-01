"""Offline Excel and self-contained HTML from a single run, including failed phases."""

import argparse
import base64
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

from .environment import rows as environment_rows


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def text(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value) if value is not None else ""


def outcome(events):
    if any(e["result"] == "EXECUTION_ERROR" for e in events):
        return "ERROR"
    if any(e["result"] == "EXPECTATION_FAILED" for e in events):
        return "FAIL"
    if any(e["result"] == "SKIPPED" for e in events):
        return "SKIP"
    if [e["phase"] for e in events] == ["setup", "call", "teardown"] and all(
        e["result"] == "PASSED" for e in events
    ):
        return "PASS"
    return "INCOMPLETE"


def check_row(key, step, row):
    condition = {**step.get("check", {}), **row}
    return [
        key,
        step["line"],
        step.get("operation", step.get("actual_expression", step.get("expected"))),
        condition.get("description"),
        condition.get("operator"),
        condition.get("expected"),
        condition.get("minimum"),
        condition.get("maximum"),
        condition.get("unit"),
        condition.get("actual"),
        row.get("result", "NOT RUN" if condition else ""),
    ]


def tables(root):
    events = defaultdict(list)
    for line in (root / "events.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        events[event["test"]].append(event)
    overview = [
        [
            "ID",
            "結果",
            "分類1",
            "分類2",
            "分類3",
            "観点",
            "準備",
            "試験内容",
            "判定基準",
            "詳細",
        ]
    ]
    detail = [
        [
            "ID",
            "行",
            "操作・測定式",
            "確認項目",
            "判定",
            "期待値",
            "下限",
            "上限",
            "単位",
            "実測値",
            "結果",
        ]
    ]
    pictures = []
    runs = [["TP", "乱数シード", "実行回数", "失敗回数", "失敗率 (%)", "経過 (s)"]]
    trace = [["要求ID", "TP", "結果"]]
    required = set(load(root / "requirements.json", []))
    covered = set()
    for folder in sorted(root.iterdir()):
        if not (folder / "case.json").is_file():
            continue
        spec = load(folder / "case.json", {})
        key = spec["id"]
        _append_endurance(runs, folder, key)
        phases = events.pop(spec["nodeid"], [])
        status = outcome(phases)
        for req in spec.get("requirement", []) or ["未紐付け"]:
            trace.append([req, key, status])
            covered.add(req)
        reason = "\n".join(e["detail"] for e in phases if "detail" in e)
        overview.append(
            [
                key,
                status,
                *[
                    spec[k]
                    for k in (
                        "category1",
                        "category2",
                        "category3",
                        "viewpoint",
                        "preparation",
                        "description",
                        "criteria",
                    )
                ],
                reason,
            ]
        )
        results = load(folder / "checks.json", {"id": key, "checks": []})
        if results["id"] != key:
            raise ValueError("Mismatched case and results")
        # A callback can execute the same source line many times.
        checks = defaultdict(list)
        for row in results["checks"]:
            checks[row["line"]].append(row)
        for step in spec["steps"]:
            for row in checks.pop(step["line"], [{}]):
                detail.append(check_row(key, step, row))
        for line, rows in checks.items():
            for row in rows:
                detail.append(check_row(key, {"line": line}, row))
        for image in spec["images"] + [
            {"file": f"failure_{r}.png", "caption": f"失敗時 {r}"}
            for r in ("scope", "logic")
        ]:
            path = folder / image["file"]
            if path.is_file() and path.resolve().parent == folder.resolve():
                from PIL import Image

                try:
                    with Image.open(path) as im:
                        im.load()
                    pictures.append((key, image["caption"], path))
                except (OSError, ValueError):
                    continue
    for node, phases in events.items():
        overview.append(
            [
                node,
                outcome(phases),
                *([""] * 7),
                "\n".join(e.get("detail", "") for e in phases),
            ]
        )
    trace.extend([req, "", "NOT RUN"] for req in sorted(required - covered))
    return overview, detail, pictures, trace, runs


def _append_endurance(runs, folder, key):
    history = folder / "endurance.jsonl"
    if history.is_file():
        with history.open(encoding="utf-8") as stream:
            last = None
            for line in stream:
                if line.endswith("\n"):
                    last = line
        if last:
            r = json.loads(last)
            runs.append(
                [
                    key,
                    r["seed"],
                    r["iteration"],
                    r["failed"],
                    100 * r["failed"] / r["iteration"],
                    r["elapsed_s"],
                ]
            )


def generate(root):
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.comments import Comment
    from openpyxl.drawing.image import Image
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    root = Path(root)
    cases, detail, pictures, trace, runs = tables(root)
    counts = Counter(row[1] for row in cases[1:])
    title = f"MCU Test Bench　{root.parent.name} / {root.name}"
    book = Workbook()
    book.remove(book.active)
    book.properties.title = title
    html = [
        '<!doctype html><html lang="ja"><meta charset="utf-8"><title>MCU Test Bench Report</title><style>body{font:15px system-ui;color:#173852;margin:3%}h2{border-left:6px solid #00786b;padding-left:10px}table{border-collapse:collapse;width:100%}th{background:#183950;color:white}td,th{border:1px solid #d2e0e7;padding:9px;white-space:pre-wrap;overflow-wrap:anywhere;max-width:26em}tr:nth-child(even){background:#eff6f7}.PASS{color:#006a50}.FAIL,.ERROR{color:#b42318}img{max-width:100%}figure{break-inside:avoid}</style><h1>'
        + escape(title)
        + "</h1>"
    ]
    html.append("<p>" + "　".join(f"{k} {n}" for k, n in counts.items()) + "</p>")
    for label, rows, widths in [
        ("試験一覧", cases, [23, 15, 18, 21, 25, 14, 40, 40, 46, 60]),
        ("操作と判定", detail, [23, 7, 48, 29, 13, 25, 13, 13, 10, 22, 14]),
        ("要求対応", trace, [35, 60, 20]),
        ("連続試験", runs, [32, 18, 16, 16, 16, 20]),
        ("実行環境", environment_rows(load(root / "environment.json", None)), [34, 80]),
    ]:
        sheet = book.create_sheet(label)
        sheet.freeze_panes = "C2"
        sheet.oddHeader.center.text = title
        for i, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = width
        html.append(f"<h2>{label}</h2><table>")
        for i, row in enumerate(rows, 1):
            html.append("<tr>")
            sheet.row_dimensions[i].height = 26 if i == 1 else 65
            for j, value in enumerate(row, 1):
                raw = ILLEGAL_CHARACTERS_RE.sub("", text(value))
                cell = sheet.cell(i, j)
                if isinstance(value, (int, float)):
                    cell.value = value
                else:
                    cell.value = raw
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if i == 1 or raw in ("FAIL", "ERROR", "PASS"):
                    color = (
                        "19394D" if i == 1 else "00786B" if raw == "PASS" else "AF341C"
                    )
                    cell.fill = PatternFill("solid", fgColor=color)
                    cell.font = Font(color="FFFFFF", bold=True)
                tag = "th" if i == 1 else "td"
                cls = raw if raw in ("PASS", "FAIL", "ERROR") else ""
                html.append(f'<{tag} class="{cls}">{escape(raw)}</{tag}>')
            html.append("</tr>")
        html.append("</table>")
        sheet.auto_filter.ref = sheet.dimensions
    sheet = book.create_sheet("波形")
    sheet.oddHeader.center.text = title
    sheet.column_dimensions["A"].width = 110
    html.append("<h2>波形</h2>")
    for i, (key, caption, path) in enumerate(pictures):
        title = f"{key}　{caption}"
        sheet.cell(2 * i + 1, 1, title).data_type = "s"
        img = Image(path)
        ratio = min(1, 740 / img.width, 550 / img.height)
        img.width, img.height = img.width * ratio, img.height * ratio
        sheet.row_dimensions[2 * i + 2].height = img.height * 0.75 + 6
        sheet.add_image(img, f"A{2 * i + 2}")
        mime = "png" if path.suffix == ".png" else "jpeg"
        encoded = base64.b64encode(path.read_bytes()).decode()
        html.append(
            f'<figure><figcaption>{escape(title)}</figcaption><img src="data:image/{mime};base64,{encoded}"></figure>'
        )
    book["試験一覧"]["A1"].comment = Comment(book.properties.title, "MCU Test Bench")
    book.save(root / "report.xlsx")
    (root / "report.html").write_text("".join(html) + "</html>", encoding="utf-8")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(generate(parser.parse_args().directory))
