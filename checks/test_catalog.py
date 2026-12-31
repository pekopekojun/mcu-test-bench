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
    分類: {bad}
    準備: setup
    観点: review
    """
    assert True
''',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="classification"):
        export(tmp_path)
