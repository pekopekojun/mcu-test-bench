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
    images: tuple[image, ...] = ()

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name != "images" and (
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
