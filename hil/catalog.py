"""Export TP specifications without importing or executing test modules."""

import argparse
import ast
import itertools
import json
import re
from pathlib import Path


def variants(fn):
    cases = [{}]
    for mark in fn.decorator_list:
        if (
            not isinstance(mark, ast.Call)
            or ast.unparse(mark.func) != "pytest.mark.parametrize"
        ):
            raise ValueError("Only literal pytest.mark.parametrize is supported")
        names, values = map(ast.literal_eval, mark.args)
        if isinstance(names, str):
            names = [name.strip() for name in names.split(",")]
        if mark.keywords or not values:
            raise ValueError("Use nonempty positional parameter lists")
        cases = [
            {
                **params,
                **dict(zip(names, (row,) if len(names) == 1 else row, strict=True)),
            }
            for params, row in itertools.product(cases, values)
        ]
    return cases


def steps(body, source, params, depth=0):
    def render(node):
        text = ast.get_source_segment(source, node)
        for name in sorted(
            (n for n in ast.walk(node) if isinstance(n, ast.Name) and n.id in params),
            key=lambda n: (n.lineno, n.col_offset),
            reverse=True,
        ):
            lines = text.splitlines(keepends=True)
            index = name.lineno - node.lineno
            offset = name.col_offset - (node.col_offset if index == 0 else 0)
            raw = lines[index].encode()
            lines[index] = (
                raw[:offset]
                + repr(params[name.id]).encode()
                + raw[offset + len(name.id) :]
            ).decode()
            text = "".join(lines)
        return text

    for stmt in body:
        row = {"line": stmt.lineno, "depth": depth}
        nested = []
        if isinstance(stmt, ast.Assert):
            row["expected"] = render(stmt.test)
        elif isinstance(stmt, ast.With):
            row["operation"] = "with " + ", ".join(
                render(i.context_expr) for i in stmt.items
            )
            nested = stmt.body
        elif isinstance(stmt, ast.FunctionDef):
            row["operation"] = "callback " + stmt.name
            nested = stmt.body
        elif isinstance(stmt, (ast.Expr, ast.Assign, ast.AnnAssign)):
            row["operation"] = render(stmt)
        else:
            raise ValueError(f"Unsupported statement at line {stmt.lineno}")
        yield row
        yield from steps(nested, source, params, depth + 1)


def export(folder):
    cases = {}
    for path in sorted(folder.rglob("test_*.py")):
        source = path.read_text(encoding="utf-8")
        for fn in ast.parse(source).body:
            if not getattr(fn, "name", "").startswith("test_"):
                continue
            where = f"{path.name}:{fn.lineno}"
            try:
                title, *notes = (ast.get_docstring(fn) or "").splitlines()
                tp, summary = title.split(maxsplit=1)
                fields = dict(line.split(": ", 1) for line in notes if line.strip())
                for params in variants(fn):
                    levels = [
                        part.strip()
                        for part in fields["分類"].format(**params).split("/")
                    ]
                    key = tp + (
                        "[" + ",".join(map(str, params.values())) + "]"
                        if params
                        else ""
                    )
                    if (
                        not re.fullmatch(r"TP[0-9]+", tp)
                        or key in cases
                        or len(levels) != 3
                        or not all(levels)
                    ):
                        raise ValueError(
                            "Invalid TP ID, duplicate case or invalid classification"
                        )
                    sequence = list(steps(fn.body[1:], source, params))
                    if (
                        not any("expected" in s for s in sequence)
                        or not fields["準備"].strip()
                        or not fields["観点"].strip()
                    ):
                        raise ValueError("Preparation, viewpoint and assert required")
                    cases[key] = dict(
                        id=key,
                        category1=levels[0],
                        category2=levels[1],
                        category3=levels[2],
                        preparation=fields["準備"],
                        description=summary.format(**params),
                        viewpoint=fields["観点"],
                        steps=sequence,
                        parameters=params,
                        source=path.relative_to(folder.parent).as_posix(),
                        function=fn.name,
                        line=fn.lineno,
                    )
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{where} {exc}") from exc
    if not cases:
        raise ValueError("No test cases")
    return {"schema_version": 1, "cases": [cases[k] for k in sorted(cases)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", type=Path, default=Path("artifacts/tp_catalog.json"))
    args = parser.parse_args()
    data = export(Path("tp"))
    args.o.parent.mkdir(parents=True, exist_ok=True)
    args.o.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(len(data["cases"]), args.o)


if __name__ == "__main__":
    main()
