"""Typed TP metadata shared by pytest and the offline catalog."""

import ast
import inspect
import re
from dataclasses import dataclass, fields
from typing import Callable, TypeVar

from .expectations import expect_equal as expect_equal
from .expectations import expect_range as expect_range
from .plan import wait_until as wait_until

F = TypeVar("F", bound=Callable)


@dataclass(frozen=True)
class image:
    file: str
    caption: str

    def __post_init__(self):
        if (
            not isinstance(self.caption, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]+\.(png|jpe?g)", self.file)
            or not self.caption.strip()
        ):
            raise ValueError(f"Invalid image: {self.file}")


@dataclass(frozen=True, kw_only=True)
class case:
    id: str
    category1: str
    category2: str
    category3: str
    description: str
    preparation: str
    viewpoint: str
    criteria: str
    requirement: tuple[str, ...] = ()
    images: tuple[image, ...] = ()

    def __post_init__(self):
        if (
            not isinstance(self.requirement, (tuple, list))
            or any(not isinstance(v, str) or not v.strip() for v in self.requirement)
            or len(set(self.requirement)) != len(self.requirement)
        ):
            raise ValueError("Expected unique requirement IDs")
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name not in ("images", "requirement") and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"Required string: {field.name}")
        if not re.fullmatch(r"TP[0-9]+", self.id):
            raise ValueError(f"Invalid TP ID: {self.id}")

    def __call__(self, fn: F) -> F:
        if hasattr(fn, "tp_case"):
            raise ValueError("Duplicate @tp.case")
        node = ast.parse(inspect.getsource(fn)).body[0]
        setattr(fn, "tp_case", self)
        setattr(fn, "tp_images", self.evidence(node))
        return fn

    def evidence(self, node):
        images = list(self.images)
        for call in sorted(
            (c for c in ast.walk(node) if isinstance(c, ast.Call)),
            key=lambda c: c.lineno,
        ):
            if not (
                isinstance(call.func, ast.Attribute)
                and call.func.attr == "save"
                and call.args
                and isinstance(call.args[0], ast.Name)
                and call.args[0].id == "evidence_dir"
            ):
                continue
            if len(call.args) != 2:
                raise ValueError("Use save(evidence_dir, 'name', caption='...')")
            name = ast.literal_eval(call.args[1])
            options = {k.arg: ast.literal_eval(k.value) for k in call.keywords}
            images.append(image(name + ".png", options.get("caption", name)))
        if len({i.file.lower() for i in images}) != len(images):
            raise ValueError("Duplicate image file")
        return [dict(file=i.file, caption=i.caption, required=True) for i in images]


def endurance(
    action, *, folder, iterations=None, duration_s=None, seed=0, stop_on_failure=True
):
    """action(index, rng) raises AssertionError on a DUT failure."""
    import json
    import random
    import time

    from .sources import bounded, integer

    if iterations is None and duration_s is None:
        raise ValueError("Specify iterations or duration_s")
    if iterations is not None:
        integer(iterations, 1, 10**9)
    if duration_s is not None:
        bounded(duration_s, 0.001, 31536000)
    rng = random.Random(seed)
    start = time.monotonic()
    count = failed = 0
    with (folder / "endurance.jsonl").open("x", encoding="utf8") as out:
        while (iterations is None or count < iterations) and (
            duration_s is None or time.monotonic() - start < duration_s
        ):
            error = None
            count += 1
            try:
                action(count, rng)
            except Exception as exc:
                failed += 1
                error = repr(exc)
                if stop_on_failure or not isinstance(exc, AssertionError):
                    raise
            finally:
                print(
                    json.dumps(
                        dict(
                            seed=seed,
                            iteration=count,
                            failed=failed,
                            error=error,
                            elapsed_s=time.monotonic() - start,
                        )
                    ),
                    file=out,
                    flush=True,
                )
    if failed or not count:
        raise AssertionError(f"{failed} failures in {count} iterations")
    return count
