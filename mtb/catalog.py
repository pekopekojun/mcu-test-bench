"""Export TP specifications without importing or executing test modules."""

import argparse
import ast
import itertools
import json
from pathlib import Path

from . import tp
from .expectations import encode, validate_range


def variants(fn):
    cases = [{}]
    for mark in reversed(fn.decorator_list):
        if (
            isinstance(mark, ast.Call)
            and ast.unparse(mark.func) == "pytest.mark.pico_timeout"
        ):
            if (
                len(mark.args) != 1
                or mark.keywords
                or type(ast.literal_eval(mark.args[0])) is not int
                or not 1 <= ast.literal_eval(mark.args[0]) <= 2147483
            ):
                raise ValueError("Expected literal Pico timeout in seconds")
            continue
        if isinstance(mark, ast.Call) and ast.unparse(mark.func) == "tp.case":
            continue
        if (
            not isinstance(mark, ast.Call)
            or ast.unparse(mark.func) != "pytest.mark.parametrize"
        ):
            raise ValueError("Unsupported TP decorator")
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

    def condition(call):
        op = ast.unparse(call.func).removeprefix("tp.expect_")
        args = {kw.arg: kw.value for kw in call.keywords}
        required = {"description", "actual"} | (
            {"expected"} if op == "equal" else {"minimum", "maximum"}
        )
        if (
            call.args
            or len(args) != len(call.keywords)
            or not required <= args.keys() <= required | {"unit"}
        ):
            raise ValueError("Invalid check arguments")
        actual = render(args.pop("actual"))
        options = dict(operator=op, unit="")
        for key, node in args.items():
            try:
                value = ast.literal_eval(render(node))
            except ValueError:
                if key != "expected":
                    raise ValueError(f"Use a literal for {key}") from None
                value = {"expression": render(node)}
            options[key] = encode(value)
        if op == "range":
            validate_range(options["minimum"], options["maximum"])
            expr = f"{options['minimum']} <= {actual} <= {options['maximum']}"
        else:
            expr = f"{actual} == {render(args['expected'])}"
        return dict(check=options, actual_expression=actual, expected=expr)

    for stmt in body:
        row = {"line": stmt.lineno, "depth": depth}
        nested = []
        if isinstance(stmt, ast.Assert):
            row["expected"] = render(stmt.test)
        elif (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Call)
            and ast.unparse(stmt.value.func) in ("tp.expect_equal", "tp.expect_range")
        ):
            row.update(condition(stmt.value))
        elif (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Call)
            and ast.unparse(stmt.value.func) == "tp.wait_until"
        ):
            args = {k.arg: k.value for k in stmt.value.keywords}
            required = {"condition", "timeout_ms", "description"}
            if stmt.value.args or not required <= args.keys() <= required | {
                "interval_ms"
            }:
                raise ValueError("Invalid wait_until arguments")
            timeout = ast.literal_eval(render(args["timeout_ms"]))
            row.update(
                check=dict(
                    operator="wait",
                    unit="ms",
                    maximum=timeout,
                    description=ast.literal_eval(render(args["description"])),
                ),
                actual_expression=render(args["condition"]),
                expected=f"True within {timeout} ms",
                operation=render(stmt),
            )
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


def metadata(fn):
    marks = [
        m
        for m in fn.decorator_list
        if isinstance(m, ast.Call) and ast.unparse(m.func) == "tp.case"
    ]
    if len(marks) != 1 or marks[0].args:
        raise ValueError("Expected one @tp.case with keyword arguments")
    options = {}
    for kw in marks[0].keywords:
        if not kw.arg or kw.arg in options:
            raise ValueError("Invalid or duplicate field")
        if kw.arg == "images":
            if not isinstance(kw.value, (ast.Tuple, ast.List)):
                raise ValueError("Expected literal image list or tuple")
            images = []
            for item in kw.value.elts:
                if (
                    not isinstance(item, ast.Call)
                    or ast.unparse(item.func) != "tp.image"
                ):
                    raise ValueError("Expected tp.image")
                images.append(
                    tp.image(
                        *map(ast.literal_eval, item.args),
                        **{k.arg: ast.literal_eval(k.value) for k in item.keywords},
                    )
                )
            options["images"] = tuple(images)
        else:
            options[kw.arg] = ast.literal_eval(kw.value)
    return tp.case(**options)


def case_id(tp, params):
    return tp + ("[" + ",".join(map(str, params.values())) + "]" if params else "")


def export(folder):
    cases = {}
    for path in sorted(folder.rglob("test_*.py")):
        source = path.read_text(encoding="utf-8")
        for fn in ast.parse(source).body:
            if not getattr(fn, "name", "").startswith("test_"):
                continue
            where = f"{path.name}:{fn.lineno}"
            try:
                spec = metadata(fn)
                images = spec.evidence(fn)
                body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
                for params in variants(fn):
                    levels = [
                        value.format(**params).strip()
                        for value in (spec.category1, spec.category2, spec.category3)
                    ]
                    key = case_id(spec.id, params)
                    if key in cases or not all(levels):
                        raise ValueError("Duplicate case or invalid classification")
                    sequence = list(steps(body, source, params))
                    if not images and not any("expected" in s for s in sequence):
                        raise ValueError("Expected assert or image")
                    cases[key] = dict(
                        id=key,
                        requirement=list(spec.requirement),
                        category1=levels[0],
                        category2=levels[1],
                        category3=levels[2],
                        preparation=spec.preparation,
                        description=spec.description.format(**params),
                        viewpoint=spec.viewpoint,
                        criteria=spec.criteria,
                        steps=sequence,
                        images=images,
                        parameters=params,
                        source=path.relative_to(folder.parent).as_posix(),
                        function=fn.name,
                        line=fn.lineno,
                    )
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{where} {exc}") from exc
    if not cases:
        raise ValueError("No test cases")
    return {"schema_version": 4, "cases": [cases[k] for k in sorted(cases)]}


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
