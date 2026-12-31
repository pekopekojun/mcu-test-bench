import json
from pathlib import Path

import pytest

from hil.catalog import export


def test_catalog_matches_repository():
    root = Path(__file__).resolve().parents[1]
    data = export(root / "tp")
    assert data == json.loads(
        (root / "docs/tp_catalog.json").read_text(encoding="utf-8")
    )
    uart = [c for c in data["cases"] if c["id"].startswith("TP10[")]
    assert len(uart) == 2
    for case in uart:
        assert case["parameters"]["expected"] in case["steps"][3]["expected"]
        assert case["parameters"]["fault_name"] in case["category3"]
    spi = next(c for c in data["cases"] if c["id"] == "TP11")
    assert "clock_bits=12" in spi["steps"][2]["operation"]
    assert data["schema_version"] == 3
    assert spi["viewpoint"] == "異常系"
    assert "クロック不足" in spi["acceptance_criteria"]
    assert "SHORT" in spi["steps"][3]["expected"]


SPEC = """@tp.case(id="TP15", category1="CAN/CAN FD", category2="TX/RX",
category3="正常系", description="capture", preparation="connect", viewpoint="正常系", acceptance_criteria="review",
images=(tp.image("second.jpg", "after"),))
def test_capture(lab, evidence_dir):
    \"\"\"Free text: 分類1: ignored\"\"\"
    lab.scope.capture().save(evidence_dir, "first", caption="before")
"""


@pytest.mark.parametrize(
    "before,after",
    [
        ('category3="正常系",', ""),
        ('category3="正常系"', 'category3=" "'),
        ('viewpoint="正常系",', ""),
        ('acceptance_criteria="review",', ""),
        ('acceptance_criteria="review"', 'acceptance_criteria=" "'),
        ("second.jpg", "../x.png"),
        ("second.jpg", "first.png"),
        ("category1=", "categoryX="),
        ('"review"', "arbitrary()"),
    ],
)
def test_invalid_decorators(tmp_path, before, after):
    (tmp_path / "test_bad.py").write_text(SPEC.replace(before, after), encoding="utf-8")
    with pytest.raises(ValueError, match="test_bad.py"):
        export(tmp_path)


def test_image_only_case(tmp_path):
    from PIL import Image
    from hil.images import check_images

    (tmp_path / "test_image.py").write_text(
        'raise RuntimeError("never import")\n' + SPEC, encoding="utf-8"
    )
    case = export(tmp_path)["cases"][0]
    assert case["category1"] == "CAN/CAN FD"
    assert case["category2"] == "TX/RX"
    assert case["images"][1]["caption"] == "before"
    (tmp_path / "first.png").write_bytes(b"bad")
    assert check_images(tmp_path, "TP15", case["images"]) == ["second.jpg", "first.png"]
    for image in case["images"]:
        Image.new("RGB", (4, 2)).save(tmp_path / image["file"])
    assert check_images(tmp_path, "TP15", case["images"]) == []
