"""Capture GUI screenshots in simulation. No hardware access.

python checks/capture_gui.py docs/images

CI also runs this and keeps the pictures as the gui-screenshots artifact.
"""

import base64
import os
import re
import sys
from pathlib import Path
from time import monotonic, sleep

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


ROOT = Path(__file__).resolve().parents[1]


def embed():
    """Keep the overview slides a single file that can be saved and opened."""
    page = ROOT / "docs/MTB_Overview.html"
    picture = (ROOT / "docs/images/gui_scope.png").read_bytes()
    data = base64.b64encode(picture).decode()
    text, count = re.subn(
        r'(<img id="gui" src=")[^"]*',
        lambda m: m[1] + "data:image/png;base64," + data,
        page.read_text(encoding="utf-8"),
    )
    assert count == 1
    page.write_text(text, encoding="utf-8")


def badges(path, points, ratio, crop):
    """Number the controls explained in docs/gui.md."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont

    image = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(image)
    radius = round(13 * ratio)
    font = ImageFont.truetype(
        font_manager.findfont("DejaVu Sans:bold"), round(16 * ratio)
    )
    for number, (x, y) in enumerate(points, 1):
        x, y = x * ratio, y * ratio
        box = (x - radius, y - radius, x + radius, y + radius)
        draw.ellipse(box, fill="#d9480f", outline="white", width=round(2 * ratio))
        draw.text((x, y), str(number), fill="white", font=font, anchor="mm")
    if crop:
        image = image.crop([round(v * ratio) for v in crop])
    image.quantize(128).save(path, optimize=True)


def main(folder):
    from PySide6.QtCore import QPoint

    from mtb import gui

    folder.mkdir(parents=True, exist_ok=True)
    app = gui.QApplication([])
    window = gui.Window()
    # Local profiles can reveal serial numbers or names.
    while window.profiles.count() > 1:
        window.profiles.removeItem(1)
    window.show()

    def settle(seconds=0.5):
        end = monotonic() + seconds
        while window.busy or monotonic() < end:
            app.processEvents()
            sleep(0.01)
            if monotonic() > end + 20:
                raise RuntimeError("GUI did not become idle")

    def run(action, *values):
        window.action.setCurrentIndex(window.action.findData(action))
        for field, value in zip(window.inputs, values):
            field.setText(value)
        window.execute.click()
        settle()

    def shoot(name, *widgets, crop=None):
        points = []
        for widget in widgets:
            corner = widget.mapTo(window, QPoint(0, 0))
            x, y = corner.x(), corner.y()
            if widget in (window.result, window.metrics):  # do not hide the text
                x, y = x - 16, y + 14
            points.append((max(15, x), max(15, y)))
        picture = window.grab()
        path = folder / f"{name}.png"
        if not picture.save(str(path)):
            raise RuntimeError(f"Cannot save {path}")
        badges(path, points, picture.devicePixelRatio(), crop)

    try:
        settle()
        shoot("gui_start", window.profiles, window.start)
        window.start.click()
        settle()
        window.action.setCurrentIndex(window.action.findData("square"))
        settle()
        left = (0, 104, 346, 480)
        shoot("gui_square", window.action, window.inputs[0], window.execute, crop=left)
        run("square")
        run("scope")
        shoot(
            "gui_scope",
            window.action,
            window.execute,
            window.result,
            window.canvas,
            window.metrics,
            window.save,
            window.awg_off,
            window.stop,
            window.log,
        )
        run("spi", "XYZ")
        shoot("gui_input_error", window.result, crop=left)
    finally:
        window.close()
        settle()


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    main(target)
    if target == ROOT / "docs/images":
        embed()
