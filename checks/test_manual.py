from contextlib import ExitStack
from time import monotonic, sleep

import pytest

from mtb.manual import Session


def test_cleanup_after_failed_stop():
    events = []

    def fail():
        events.append("power")
        raise OSError("USB")

    s = Session()
    s.connections.callback(events.append, "disconnect")
    s.outputs = {"awg": ExitStack(), "power": ExitStack()}
    s.outputs["awg"].callback(events.append, "awg")
    s.outputs["power"].callback(fail)
    with pytest.raises(OSError, match="USB"):
        s.close()
    assert events == ["power", "awg", "disconnect"]
    assert not s.outputs


def test_gui_simulation(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from mtb import gui

    app = gui.QApplication.instance() or gui.QApplication([])
    w = gui.Window()

    def wait():
        deadline = monotonic() + 10
        while w.busy:
            app.processEvents()
            sleep(0.01)
            assert monotonic() < deadline

    try:
        assert not w.real
        w.start.click()
        wait()
        assert w.connected and not w.active
        monkeypatch.setattr(gui, "ROOT", tmp_path)
        for key in ("square", "scope", "logic", "supply"):
            w.action.setCurrentIndex(w.action.findData(key))
            assert w.execute.isEnabled()
            w.execute.click()
            wait()
            assert w.connected, w.log.toPlainText()
            if key in ("scope", "logic"):
                w.save.click()
        for ext in ("png", "csv"):
            assert (
                len(list((tmp_path / "artifacts/gui/simulation").rglob("*." + ext)))
                >= 2
            )
        assert set(w.active) == {"awg", "power"}
        assert not w.execute.isEnabled()
        w.stop.click()
        wait()
        assert not w.connected and not w.session.outputs
    finally:
        w.close()
        wait()
