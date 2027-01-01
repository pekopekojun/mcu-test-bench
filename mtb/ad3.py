"""One WaveForms device handle per TP. W1 and scope channels are one-based."""

import time
from contextlib import contextmanager

import pydwf as dwf

from .limits import valid_spi, valid_uart, MAX_SPI_BYTES, MAX_UART_CHARS
from .bench import RigError

from .sources import WaveSource, bounded, integer
from .wave import Wave


class Discovery(WaveSource):
    def __init__(
        self,
        device,
        *,
        channel=1,
        output=1,
        max_v=3.3,
        points=4096,
        rate_hz=2e6,
        range_v=25,
    ):
        super().__init__(max_v)
        self.device = device
        self.input = integer(channel, 1, 2) - 1
        self.output = integer(output, 1, 2) - 1
        self.points = integer(points, 32, 32768)
        self.rate = bounded(rate_hz, 1e4, 125e6)
        self.range = bounded(range_v, 0.1, 50)

    def start(self, hz, duty, low, high):
        out = self.device.analogOut
        ch = self.output
        node = dwf.DwfAnalogOutNode.Carrier
        out.reset(ch)
        out.nodeEnableSet(ch, node, 1)
        out.nodeFunctionSet(
            ch,
            node,
            dwf.DwfAnalogOutFunction.Square if hz else dwf.DwfAnalogOutFunction.DC,
        )
        out.nodeOffsetSet(ch, node, (high + low) / 2)
        if hz:
            out.nodeFrequencySet(ch, node, hz)
            out.nodeAmplitudeSet(ch, node, (high - low) / 2)
            out.nodeSymmetrySet(ch, node, duty)
        out.configure(ch, 1)

    def stop(self):
        self.device.analogOut.configure(self.output, 0)
        self.device.analogOut.reset(self.output)

    def _acquire(self, engine, on_armed=None):
        engine.acquisitionModeSet(dwf.DwfAcquisitionMode.Single)
        engine.triggerSourceSet(
            dwf.DwfTriggerSource.None_
            if on_armed is None
            else dwf.DwfTriggerSource.DetectorDigitalIn
        )
        engine.bufferSizeSet(self.points)
        if engine.bufferSizeGet() != self.points:
            raise RigError("Capture buffer size unavailable in this configuration")
        try:
            engine.configure(True, True)
            deadline = time.monotonic() + 5
            if on_armed is not None:
                while True:
                    state = engine.status(False)
                    if state in (dwf.DwfState.Armed, dwf.DwfState.Wait):
                        break
                    if state in (dwf.DwfState.Done, dwf.DwfState.Triggered):
                        raise RigError("Premature trigger before stimulus")
                    if time.monotonic() >= deadline:
                        raise RigError("AD3 did not arm")
                    time.sleep(0.002)
                on_armed()
                deadline = time.monotonic() + 5
            while engine.status(True) != dwf.DwfState.Done:
                if time.monotonic() >= deadline:
                    raise RigError("AD3 acquisition timeout")
                time.sleep(0.002)
            if engine.statusSamplesValid() < self.points:
                raise RigError("Incomplete AD3 acquisition")
        except BaseException:
            engine.configure(False, False)
            raise

    def capture(self):
        adc = self.device.analogIn
        adc.reset()
        adc.channelEnableSet(1 - self.input, False)
        adc.channelEnableSet(self.input, True)
        adc.channelRangeSet(self.input, self.range)
        adc.frequencySet(self.rate)
        time.sleep(0.05)  # let the analog front end settle after range changes
        self._acquire(adc)
        return Wave(adc.statusData(self.input, self.points), adc.frequencyGet())

    def capture_bit(self, *, line, on_armed=None):
        return self.capture_lines([line], on_armed=on_armed)[0]

    def capture_lines(self, lines, *, on_armed=None):
        for line in lines:
            integer(line, 0, 15)
        line = lines[0]
        logic = self.device.digitalIn
        logic.reset()
        clock = logic.internalClockInfo()
        logic.dividerSet(max(1, round(clock / self.rate)))
        logic.sampleFormatSet(16)
        if on_armed is not None:
            logic.triggerSet(0, 0, 1 << line, 0)
            logic.triggerAutoTimeoutSet(0)
            logic.triggerPositionSet(self.points - self.points // 8)
        else:
            logic.triggerPositionSet(self.points)
        self._acquire(logic, on_armed)
        raw = logic.statusData(self.points, 16)
        rate = clock / logic.dividerGet()
        return [Wave((raw >> ch) & 1, rate, "bit") for ch in lines]

    def query(self, command):
        if not valid_uart(command):
            raise ValueError(
                f"UART expects 1..{MAX_UART_CHARS} printable ASCII characters"
            )
        uart = self.device.protocol.uart
        uart.reset()
        try:
            uart.rateSet(115200)
            uart.bitsSet(8)
            uart.paritySet(0)
            uart.stopSet(1)
            uart.txSet(6)
            uart.rxSet(7)
            uart.rx(0)
            uart.tx(command.encode("ascii") + b"\n")
            data = bytearray()
            deadline = time.monotonic() + 0.5
            while time.monotonic() < deadline:
                chunk, err = uart.rx(128)
                if err:
                    raise RigError("UART receive error")
                data.extend(chunk)
                if len(data) > 128 or b"\n" in data[:-1]:
                    raise RigError("Unexpected UART frame")
                if data.endswith(b"\n"):
                    return data.rstrip(b"\r\n").decode("ascii")
                time.sleep(0.001)
            raise RigError("No complete UART line")
        finally:
            uart.reset()

    def transfer(self, data):
        if not isinstance(data, bytes) or not valid_spi(data):
            raise ValueError(f"Expected 1..{MAX_SPI_BYTES} SPI bytes")
        spi = self.device.protocol.spi
        spi.reset()
        try:
            spi.frequencySet(500000)
            spi.clockSet(3)
            spi.dataSet(0, 4)
            spi.dataSet(1, 5)
            spi.modeSet(0)
            spi.orderSet(1)
            spi.select(2, 1)
            try:
                spi.select(2, 0)
                return bytes(spi.writeRead(1, 8, list(data)))
            finally:
                spi.select(2, 1)
        finally:
            spi.reset()


@contextmanager
def ad3(log, *, serial, **options):
    if not serial:
        raise RigError("Specify full WaveForms serial number")
    lib = dwf.DwfLibrary()
    enum = lib.deviceEnum
    found = [
        i for i in range(enum.enumerateDevices()) if enum.serialNumber(i) == serial
    ]
    if len(found) != 1 or "analogdiscovery3" not in enum.deviceName(
        found[0]
    ).lower().replace(" ", ""):
        raise RigError(
            "Expected exactly one Analog Discovery 3 with the configured serial"
        )
    log(dict(model=enum.deviceName(found[0]), serial=serial))
    with lib.deviceControl.open(found[0]) as device:
        device.autoConfigureSet(1)
        instrument = Discovery(device, **options)
        try:
            yield dict(
                scope=instrument,
                logic=instrument,
                awg=instrument,
                uart=instrument,
                spi=instrument,
            )
        finally:
            if instrument.active:
                instrument.stop()
