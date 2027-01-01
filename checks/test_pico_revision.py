"""The firmware ID is a release contract, including across source-only changes."""

import ast
import hashlib
import os
from pathlib import Path
import subprocess
from mtb.bench import PICO_FW

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = {
    "2.1.0": "04df2b18027a42bf2f1daf73c71f487f94d76010fcc0170d61577f1f3305abba",
}


def version(source):
    values = [
        ast.literal_eval(n.value)
        for n in ast.parse(source).body
        if isinstance(n, ast.Assign)
        for t in n.targets
        if isinstance(t, ast.Name) and t.id == "FW_VERSION"
    ]
    assert len(values) == 1
    return values[0]


def test_pico_release_id():
    source = (ROOT / "pico/main.py").read_text(encoding="utf-8")
    current = version(source)
    assert current == PICO_FW
    digest = hashlib.sha256(source.encode()).hexdigest()
    assert REVISIONS.get(current) == digest, (
        f"Bump FW_VERSION and PICO_FW and append {current}: {digest}"
    )
    base = os.getenv("MTB_BASE_SHA", "")
    if base and base.strip("0"):
        old = subprocess.check_output(
            ["git", "show", base + ":pico/main.py"], cwd=ROOT, encoding="utf-8"
        )
        if old != source:
            assert version(old) != current, (
                "Pico source changed without a firmware version bump"
            )
