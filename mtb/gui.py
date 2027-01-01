"""Run python -m mtb.gui to inspect a rig without running a test plan."""

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .bench import RigError

from .manual import InputError, Session, load_profile
from .signals import Traces
from .wave import Wave

# Label, required rig role, editable fields
ACTIONS = {
    "square": (
        "矩形波を出力",
        "awg",
        {"周波数 (Hz)": "16000", "Duty (%)": "25", "Low (V)": "0", "High (V)": "3.3"},
    ),
    "dc": ("直流を出力", "awg", {"電圧 (V)": "1.65"}),
    "scope": ("オシロで取得", "scope", {}),
    "dho_current": ("DHO の現在値を読む", "scope", {}),
    "logic": ("ロジアナで取得", "logic", {"入力番号 (カンマ区切り)": "0"}),
    "supply": ("電源を ON", "power", {"電圧 (V)": "3.3", "電流制限 (A)": "0.1"}),
    "measure": ("電源の実測値を読む", "power", {}),
    "adc": ("ADC 電圧を読む", "adc", {"GP 番号": "26"}),
    "gpio": ("GPIO を入力に切替・読出し", "gpio", {"GP 番号": "21"}),
    "uart": ("UART 送受信", "uart", {"コマンド": "PING"}),
    "spi": ("SPI 送受信", "spi", {"送信データ (HEX)": "A5 5A"}),
    "debug": ("SWD で CPUID を読む", "debug", {}),
}
STYLE = """
QWidget {background:#eff3f6;color:#17354a;font-size:14px}
QLabel#title {font-size:23px;font-weight:700}
QFrame#panel,QFrame#panel QLabel {background:white}
QFrame#panel {border-radius:9px}
QPushButton,QComboBox,QLineEdit {background:white;border:1px solid #bbcbd5;padding:7px;border-radius:5px}
QPushButton:hover {border-color:#00897b}
QPushButton#go {background:#00776d;color:white;font-weight:600}
QPushButton#stop {color:white;background:#ae343a;font-weight:600}
QPushButton:disabled,QPushButton#go:disabled,QPushButton#stop:disabled {background:#e1e8ee;color:#8193a0}
QPlainTextEdit {background:white;border:1px solid #cedce4;padding:6px}
"""
ROOT = Path(__file__).resolve().parents[1]


def button(layout, title, fn, style=""):
    b = QPushButton(title)
    b.setObjectName(style)
    b.clicked.connect(fn)
    layout.addWidget(b)
    return b


class Window(QWidget):
    done = Signal(str, object, object)
    event = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MCU Test Bench  |  測定器の動作確認")
        self.resize(1110, 775)
        self.setStyleSheet(STYLE)
        self.session = Session()
        self.active = ()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = self.connected = self.stopping = self.quitting = False
        self.trace = None
        self.done.connect(self.finish, Qt.ConnectionType.QueuedConnection)
        self.event.connect(self.note)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        header = QHBoxLayout()
        root.addLayout(header)
        title = QLabel("MCU Test Bench    /    測定器チェック")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        self.state = QLabel()
        header.addWidget(self.state)
        self.stop = button(header, "全出力停止・切断", self.disconnect, "stop")
        bar = QHBoxLayout()
        root.addLayout(bar)
        self.profiles = QComboBox()
        self.profiles.addItem("模擬   /   sim.json", str(ROOT / "profiles/sim.json"))
        for path in sorted((ROOT / "profiles").glob("*.local.json")):
            self.profiles.addItem("実機   /   " + path.name, str(path))
        bar.addWidget(self.profiles, 1)
        self.browse = button(bar, "実機設定を選択…", self.choose)
        self.start = button(bar, "接続", self.open, "go")
        self.awg_off = button(bar, "信号 OFF", lambda: self.submit("awg_off"))
        self.power_off = button(bar, "電源 OFF", lambda: self.submit("power_off"))
        body = QHBoxLayout()
        root.addLayout(body, 1)
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(316)
        body.addWidget(panel)
        left = QVBoxLayout(panel)
        left.setContentsMargins(16, 18, 16, 18)
        left.setSpacing(12)
        left.addWidget(QLabel("操作"))
        self.action = QComboBox()
        left.addWidget(self.action)
        self.action.currentIndexChanged.connect(self.fields)
        self.device = QLabel()
        self.device.setWordWrap(True)
        left.addWidget(self.device)
        self.form = QFormLayout()
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        left.addLayout(self.form)
        self.execute = button(left, "実行", self.run, "go")
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setStyleSheet("font-size:16px;color:#00685f;font-weight:600")
        left.addWidget(self.result)
        left.addStretch()
        hint = QLabel(
            "出力は OFF または切断まで継続します。\n通信異常時は本体で停止してください。"
        )
        hint.setWordWrap(True)
        left.addWidget(hint)
        right = QVBoxLayout()
        body.addLayout(right, 1)
        self.figure = Figure(figsize=(6, 3), facecolor="#112a3c", layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.figure)
        tools = QHBoxLayout()
        tools.addWidget(NavigationToolbar2QT(self.canvas, self))
        tools.addStretch()
        self.save = button(tools, "PNG・CSV を保存", self.export)
        right.addLayout(tools)
        right.addWidget(self.canvas, 1)
        self.metrics = QLabel()
        self.metrics.setWordWrap(True)
        right.addWidget(self.metrics)
        root.addWidget(QLabel("操作ログ"))
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumBlockCount(500)
        self.log.setFixedHeight(125)
        root.addWidget(self.log)
        self.profiles.currentIndexChanged.connect(self.reset)
        self.reset()
        self.note("模擬で試すには「接続」→「矩形波を出力」→「オシロで取得」")

    @property
    def real(self):
        return self.profiles.currentIndex() != 0

    def note(self, msg):
        self.log.appendPlainText(datetime.now().strftime("%H:%M:%S") + "   " + str(msg))

    def reset(self):
        self.trace = None
        self.result.clear()
        self.action.clear()
        self.figure.clear()
        self.figure.text(
            0.5, 0.5, "WAITING FOR CAPTURE", ha="center", color="#91afbe", fontsize=13
        )
        self.canvas.draw_idle()
        self.metrics.setText("オシロまたはロジアナで波形を取得してください。")
        self.refresh()

    def refresh(self):
        idle = not self.busy and not self.stopping
        for w in (self.profiles, self.browse, self.start):
            w.setEnabled(idle and not self.connected)
        self.stop.setEnabled(not self.stopping and (self.connected or self.busy))
        self.action.setEnabled(idle and self.connected)
        op = self.action.currentData()
        blocked = (op in ("square", "dc") and "awg" in self.active) or (
            op == "supply" and "power" in self.active
        )
        self.execute.setEnabled(idle and self.connected and bool(op) and not blocked)
        self.form.setEnabled(idle and self.connected)
        self.save.setEnabled(idle and self.trace is not None)
        active = self.active
        self.awg_off.setEnabled(idle and "awg" in active)
        self.power_off.setEnabled(idle and "power" in active)
        label = (
            "停止待ち"
            if self.stopping
            else "処理中"
            if self.busy
            else "接続中"
            if self.connected
            else "未接続"
        )
        self.state.setText(
            ("実機" if self.real else "模擬")
            + "   /   "
            + label
            + "  "
            + "  ".join(k.upper() + " ON" for k in active)
        )

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "実機の設定", str(ROOT / "profiles"), "JSON (*.json)"
        )
        if path:
            self.profiles.addItem("実機   /   " + path, path)
            self.profiles.setCurrentIndex(self.profiles.count() - 1)

    def confirm(self, msg):
        return (
            not self.real
            or QMessageBox.question(
                self,
                "実機操作の確認",
                msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def open(self):
        try:
            self.profile = load_profile(self.profiles.currentData(), self.real)
            roles = self.profile["roles"]
            if not any(role in roles for _, role, _ in ACTIONS.values()):
                raise RigError("この構成に GUI 対応の役割がありません")
            devices = "\n".join(f"{k}  {v}" for k, v in self.profile["devices"].items())
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            RigError,
        ) as e:
            self.note(e)
            return
        if self.confirm(
            "配線と出力 OFF を確認してください。以下の全機器に接続します。\n" + devices
        ):
            self.reset()
            self.submit("open")

    def fields(self):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.inputs = []
        op = self.action.currentData()
        if not op:
            self.device.clear()
            return
        _, role, params = ACTIONS[op]
        name = self.profile["roles"][role]
        self.device.setText(name + "   /   " + self.profile["devices"][name]["driver"])
        for label, default in params.items():
            field = QLineEdit(default)
            self.form.addRow(label, field)
            self.inputs.append(field)
        self.refresh()

    def run(self):
        op = self.action.currentData()
        values = [w.text().strip() for w in self.inputs]
        try:
            self.session.parse(op, values)
        except InputError as e:
            self.result.setText(f"入力エラー  /  {e}")
            self.note(f"入力エラー   {e}   （接続と出力はそのままです）")
            return
        msg = (
            ACTIONS[op][0]
            + "   "
            + self.device.text()
            + "\n"
            + "\n".join(f"{k} = {v}" for k, v in zip(ACTIONS[op][2], values))
        )
        if op in ("square", "dc", "supply", "uart", "spi", "gpio") and not self.confirm(
            msg
        ):
            return
        self.note(msg.replace("\n", "   "))
        self.submit(op, values)

    def submit(self, op, values=()):
        self.busy = True
        self.refresh()
        profile, real = self.profile, self.real

        def task():
            try:
                if op == "open":
                    return self.session.open(
                        profile, real, lambda e: self.event.emit(str(e))
                    )
                return self.session.run(op, values)
            except Exception:
                self.session.close()
                raise

        future = self.pool.submit(task)
        future.add_done_callback(
            lambda f: self.done.emit(
                op, None if f.exception() else f.result(), f.exception()
            )
        )

    def finish(self, op, value, error):
        self.busy = False
        self.connected = self.session.lab is not None
        self.active = tuple(self.session.outputs)
        if error:
            self.result.setText("エラー  /  切断")
            self.note(f"ERROR   {error}")
            if self.real:
                QMessageBox.warning(
                    self,
                    "実機エラー",
                    f"{error}\n機器本体で出力停止を確認してください。",
                )
        elif isinstance(value, (Wave, Traces)):
            self.trace = value
            self.draw_trace()
            self.result.setText("波形取得完了")
            self.note(self.metrics.text())
        else:
            self.note(value)
            self.result.setText(str(value)[:160])
        if op == "open" and self.connected:
            for key, (title, role, _) in ACTIONS.items():
                if key == "dho_current":
                    name = self.profile["roles"].get("scope")
                    if (
                        not name
                        or self.profile["devices"][name]["driver"] != "rigol_dho"
                    ):
                        continue
                if role in self.profile["roles"] and (
                    self.real or role not in ("adc", "gpio")
                ):
                    self.action.addItem(title, key)
        if self.stopping and self.connected:
            self.submit("close")
            return
        self.stopping = False
        self.refresh()
        if self.quitting:
            self.close()

    def disconnect(self):
        self.stopping = True
        if self.busy:
            self.note("現在の機器操作が終わり次第、出力を停止して切断します。")
            self.refresh()
        else:
            self.submit("close")

    def closeEvent(self, event):
        if self.connected or self.busy:
            event.ignore()
            self.quitting = True
            if not self.stopping:
                self.disconnect()
        else:
            self.pool.shutdown(wait=False)
            event.accept()

    def draw_trace(self):
        waves = (
            self.trace.waves if isinstance(self.trace, Traces) else {"V": self.trace}
        )
        self.figure.clear()
        axes = self.figure.subplots(len(waves), 1, sharex=True, squeeze=False)[:, 0]
        summary = []
        for ax, (name, w) in zip(axes, waves.items()):
            x = np.arange(len(w.samples)) * 1e6 / w.rate_hz
            digital = w.unit == "bit"
            ax.set_facecolor("#112a3c")
            ax.plot(
                x,
                w.samples,
                color="#46e4c5" if digital else "#ffd267",
                lw=1.4,
                drawstyle="steps-post" if digital else "default",
            )
            ax.margins(x=0, y=0.2)
            ax.set_ylabel("D" + name if digital else "V", color="white")
            ax.tick_params(colors="#cce0eb")
            ax.grid(color="#315062")
            if digital:
                ax.set_yticks([0, 1])
            text = (
                f"D{name} ↑{w.rising_edges}"
                if digital
                else f"{w.samples.min():.3f} ～ {w.samples.max():.3f} V   平均 {w.samples.mean():.3f} V"
            )
            try:
                pwm = w.pwm(
                    threshold=0.5
                    if digital
                    else float((w.samples.min() + w.samples.max()) / 2)
                )
                text += f"   {pwm.frequency_hz:,.1f} Hz   {pwm.duty_percent:.2f} %"
            except RigError:
                pass
            summary.append(text)
        axes[-1].set_xlabel("Time (µs)", color="white")
        self.metrics.setText(
            f"{w.rate_hz / 1e6:g} MS/s   {len(x):,} samples   |   "
            + "    /    ".join(summary)
        )
        self.canvas.toolbar.update()
        self.canvas.draw_idle()

    def export(self):
        folder = (
            ROOT
            / "artifacts"
            / "gui"
            / ("hardware" if self.real else "simulation")
            / datetime.now().strftime("%Y%m%dT%H%M%S%f")
        )
        try:
            folder.mkdir(parents=True)
            self.trace.save(
                folder, "logic" if isinstance(self.trace, Traces) else "scope"
            )
            self.note(f"保存   {folder}")
        except (OSError, ValueError, RuntimeError) as e:
            self.note(f"保存失敗   {e}")


def main():
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
