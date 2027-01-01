"""Keep the Japanese prose polite and the troubleshooting messages real."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    ROOT / "README.md",
    *sorted((ROOT / "docs").glob("*.md")),
    *sorted((ROOT / "hardware").rglob("*.md")),
]
POLITE = re.compile(r"(です|ます|ません|でした|ました|でしょう|ください)$")


def prose(text):
    """Yield body lines. Skip code, tables, headings, HTML, images and checklists."""
    code = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith(("```", "~~~")):
            code = not code
        elif not code and not line.startswith(("|", "#", "<", "![", "- [ ]")):
            yield number, line


def plain_endings(text):
    found = []
    for number, line in prose(text):
        for sentence in re.findall(r"([^。]+)。", line):
            body = sentence.strip().rstrip("*）)」`")
            # A label with a list of nouns, such as "**必要なもの**　A、B。"
            if sentence.lstrip("- ").startswith("**") and "**　" in sentence:
                continue
            if body and not POLITE.search(body):
                found.append((number, sentence.strip()[-40:]))
    return found


def test_prose_is_polite():
    assert plain_endings("使用します。\n表示する。") == [(2, "表示する")]
    bad = {
        str(page.relative_to(ROOT)): found
        for page in PAGES
        if (found := plain_endings(page.read_text(encoding="utf-8")))
    }
    assert not bad, bad


def test_troubleshooting_messages_exist():
    files = [ROOT / "conftest.py", ROOT / "pico/main.py"]
    for folder in ("mtb", "tp"):
        files += sorted((ROOT / folder).glob("*.py"))
    source = "\n".join(f.read_text(encoding="utf-8") for f in files)
    table = (ROOT / "docs/troubleshooting.md").read_text(encoding="utf-8")
    messages = [
        message
        for cell in re.findall(r"^\| (.*?) \|", table, re.M)
        for message in re.findall(r"`([^`]+)`", cell)
    ]
    assert len(messages) > 20
    assert [m for m in messages if m not in source] == []
