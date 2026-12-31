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
    assert "SHORT" in spi["steps"][3]["expected"]


@pytest.mark.parametrize("bad", ["A/B", "A//C", "A/B/C/D"])
def test_requires_three_categories(tmp_path, bad):
    (tmp_path / "test_example.py").write_text(
        f'''raise RuntimeError("must never import")
def test_example():
    """TP01 example
    分類1: {bad}
    分類2: mode
    準備: setup
    観点: review
    """
    assert True
''',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="classification"):
        export(tmp_path)


def test_image_only_case(tmp_path):
    from PIL import Image
    from hil.images import check_images

    (tmp_path / "test_image.py").write_text(
        '''def test_capture(lab, evidence_dir):
    """TP15 capture
    分類1: CAN/CAN FD
    分類2: TX/RX
    分類3: 正常系
    準備: connect
    観点: review
    画像: first.png before
    画像: second.jpg after
    """
    lab.scope.capture().save(evidence_dir, "first")
''',
        encoding="utf-8",
    )
    case = export(tmp_path)["cases"][0]
    assert case["category1"] == "CAN/CAN FD"
    assert case["category2"] == "TX/RX"
    (tmp_path / "first.png").write_bytes(b"bad")
    assert check_images(tmp_path, "TP15", case["images"]) == ["first.png", "second.jpg"]
    for image in case["images"]:
        Image.new("RGB", (4, 2)).save(tmp_path / image["file"])
    assert check_images(tmp_path, "TP15", case["images"]) == []


@pytest.mark.parametrize(
    "line", ["分類1: duplicate", "画像: ../x.png bad", "分類: A/B/C"]
)
def test_invalid_fields(line):
    from hil.catalog import metadata

    with pytest.raises(ValueError):
        metadata(f"TP01 test\n分類1: SPI\n{line}")
