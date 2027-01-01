"""Describe the software behind one run. Best effort: never fail a test run."""

import platform
import subprocess
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PACKAGES = (
    "pytest",
    "numpy",
    "matplotlib",
    "openpyxl",
    "Pillow",
    "pyserial",
    "PyVISA",
    "pydwf",
    "hidapi",
    "logic2-automation",
    "pyocd",
    "pylink-square",
    "pyelftools",
)


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        check=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    ).stdout.strip()


def source(root):
    """Commit of this checkout. A ZIP download has none."""
    try:
        # An empty prefix means root itself is the top level, not a folder in another repo.
        if git(root, "rev-parse", "--show-prefix"):
            return dict(commit=None, modified=None)
        return dict(
            commit=git(root, "rev-parse", "HEAD"),
            modified=bool(git(root, "status", "--porcelain")),
        )
    except (OSError, subprocess.SubprocessError):
        return dict(commit=None, modified=None)


def digest(path):
    try:
        return sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def collect(root, settings):
    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    elf = settings.get("elf")
    return dict(
        schema_version=1,
        started_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        source=source(root),
        python=platform.python_version(),
        os=platform.platform(),
        packages=packages,
        # Files on this PC. Neither proves what is running on the Pico or the DUT.
        pico_main_sha256=digest(Path(root) / "pico" / "main.py"),
        dut_elf=dict(path=str(elf), sha256=digest(elf)) if elf else None,
    )


def rows(data):
    """Rows for the report. Runs made before this file existed have no data."""
    table = [["項目", "内容"]]
    if not data:
        return table
    state = {True: "変更あり", False: "変更なし", None: "不明"}
    table += [
        ["開始時刻 (UTC)", data["started_utc"]],
        ["コミット", data["source"]["commit"] or "不明"],
        ["コミット後の変更", state[data["source"]["modified"]]],
        ["Python", data["python"]],
        ["OS", data["os"]],
        ["PC 上の pico/main.py SHA-256", data["pico_main_sha256"] or "なし"],
    ]
    for device, versions in data.get("firmware", {}).items():
        table.append([device, ", ".join(versions)])
    elf = data["dut_elf"]
    if elf:
        table.append(["設定された ELF", elf["path"]])
        table.append(["設定された ELF SHA-256", elf["sha256"] or "読込み不可"])
    table += [[k, v] for k, v in data["packages"].items() if v]
    return table
