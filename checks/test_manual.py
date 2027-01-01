from contextlib import ExitStack
from pathlib import Path
from time import monotonic, sleep

import pytest

from mtb.manual import InputError, Session, load_profile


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


def test_input_error_keeps_connection_and_output():
    s = Session()
    root = Path(__file__).resolve().parents[1]
    s.open(load_profile(root / "profiles/sim.json", False), False, lambda event: None)
    try:
        s.run("square", ["16000", "25", "0", "3.3"])
        for op, values in [
            ("dc", ["1,65"]),
            ("dc", ["nan"]),
            ("square", ["16000", "25", "3", "1"]),
            ("supply", ["5", "0.1"]),
            ("logic", ["0,0"]),
            ("logic", ["0.5"]),
            ("adc", ["21"]),
            ("gpio", ["26"]),
            ("uart", [""]),
            ("spi", ["A"]),
        ]:
            with pytest.raises(InputError):
                s.parse(op, values)
        assert s.lab is not None and "awg" in s.outputs
        assert s.run("spi", ["A5 5A"]) == "A5 5A"
    finally:
        s.close()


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
        w.action.setCurrentIndex(w.action.findData("spi"))
        w.inputs[0].setText("XYZ")
        w.execute.click()
        assert not w.busy and w.connected and set(w.active) == {"awg", "power"}
        assert "入力エラー" in w.result.text()
        w.action.setCurrentIndex(w.action.findData("supply"))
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


@pytest.mark.parametrize(
    "identity,hz,duty,ok",
    [
        ("RIGOL,DHO914,SN,FW", "1.6E+04", "25", True),
        ("OTHER,XYZ,SN,FW", "1", "50", False),
        ("RIGOL,DHO814,SN,FW", "9.9E37", "50", False),
        ("RIGOL,DHO814,SN,FW", "nan", "50", False),
        ("RIGOL,DHO814,SN,FW", "10", "101", False),
        ("RIGOL,DHO814,SN,FW", "0", "0", False),
    ],
)
def test_dho_passive_readout(monkeypatch, identity, hz, duty, ok):
    from unittest.mock import Mock
    from mtb.bench import RigError

    rm = Mock()
    rm.list_resources.return_value = ("USB0::1::2::SN::INSTR",)
    dev = rm.open_resource.return_value
    dev.query.side_effect = [identity, hz, duty]
    monkeypatch.setattr("pyvisa.ResourceManager", lambda backend: rm)
    s = Session()

    def run():
        s.open(
            {
                "devices": {
                    "scope": {"driver": "rigol_dho", "serial": "SN", "channel": 2}
                },
                "roles": {"scope": "scope"},
            },
            True,
            lambda event: None,
        )
        return s.run("dho_current", [])

    try:
        if ok:
            assert run() == "CH2   16000 Hz   PDUTy (raw) 25"
            assert [c.args[0] for c in dev.query.call_args_list] == [
                "*IDN?",
                ":MEASure:ITEM? FREQuency,CHANnel2",
                ":MEASure:ITEM? PDUTy,CHANnel2",
            ]
        else:
            with pytest.raises(RigError):
                run()
        dev.write.assert_not_called()
    finally:
        s.close()
