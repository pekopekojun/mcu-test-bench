"""Validate the evidence declared by a TP and keep relative links for reports."""

import json

from PIL import Image


def check_images(folder, case, images):
    results = []
    for image in images:
        path = folder / image["file"]
        row = dict(image, valid=False)
        try:
            with Image.open(path) as picture:
                if picture.format != ("PNG" if path.suffix == ".png" else "JPEG"):
                    raise ValueError("Image format does not match extension")
                picture.verify()
            with Image.open(path) as picture:
                picture.load()
                row.update(valid=True, width=picture.width, height=picture.height)
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            row["error"] = str(exc)
        results.append(row)
    (folder / "images.json").write_text(
        json.dumps(dict(id=case, images=results), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return [r["file"] for r in results if not r["valid"]]
