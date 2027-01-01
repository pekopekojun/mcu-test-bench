"""The AI guide must stay true: its template runs and its forbidden syntax is rejected."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mtb.catalog import export

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "docs/AI_TP_Guide.md").read_text(encoding="utf-8")
BLOCKS = re.findall(r"```python\n(.*?)```", GUIDE, re.S)
CHECK = '    tp.expect_equal(actual=1, expected=1, description="x")\n'
CASE = (
    '@tp.case(id="TP97", category1="a", category2="b", category3="c", description="d", '
    'preparation="p", viewpoint="v", criteria="c")\n'
)


def source(body=CHECK, mark="", args="lab"):
    return (
        "import pytest\nfrom mtb import tp\nLIMIT = 3\n\n"
        + mark
        + CASE
        + f"def test_x({args}):\n{body}"
    )


def test_template_and_hardware_only_run_in_simulation(tmp_path):
    for name in ("bench.py", "conftest.py", "pytest.ini"):
        shutil.copy(ROOT / name, tmp_path)
    for name in ("mtb", "profiles", "targets"):
        shutil.copytree(
            ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    folder = tmp_path / "tp"
    folder.mkdir()
    shutil.copy(ROOT / "tp/conftest.py", folder)
    (folder / "test_template.py").write_text(BLOCKS[0], encoding="utf-8")
    head = "from mtb import Lab, tp\n\n\n" + CASE
    (folder / "test_hardware_only.py").write_text(head + BLOCKS[1], encoding="utf-8")
    assert len(export(folder)["cases"]) == 5
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tp", "--reports"],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "4 passed, 1 skipped" in run.stdout


@pytest.mark.parametrize(
    "text",
    [
        source("    if lab:\n        pass\n" + CHECK),
        source("    for i in range(2):\n        pass\n" + CHECK),
        source("    while False:\n        pass\n" + CHECK),
        source("    try:\n        pass\n    finally:\n        pass\n" + CHECK),
        source("    a = 1\n    a += 1\n" + CHECK),
        source("    import time\n" + CHECK),
        source(CHECK + "    return\n"),
        source(mark='@pytest.mark.parametrize("a", [1], ids=["x"])\n', args="lab, a"),
        source(
            mark='@pytest.mark.parametrize("a", [pytest.param(1)])\n', args="lab, a"
        ),
        source(mark='@pytest.mark.skip(reason="x")\n'),
        source(
            '    tp.expect_range(actual=1, minimum=0, maximum=LIMIT, description="x")\n'
        ),
        source('    tp.expect_equal(actual=1, expected=1, description=f"{lab}")\n'),
    ],
)
def test_forbidden_syntax_is_rejected(tmp_path, text):
    folder = tmp_path / "tp"
    folder.mkdir()
    (folder / "test_x.py").write_text(source(), encoding="utf-8")
    assert export(folder)
    (folder / "test_x.py").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        export(folder)
