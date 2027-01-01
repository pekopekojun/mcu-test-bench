"""Saleae Logic 8 via local Logic 2 Automation. Digital binary export v0."""

import struct
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .bench import RigError
from .sources import integer
from .wave import Wave

_HEADER = struct.Struct("<8siiIddQ")


def transitions(path, rate):
    """Reconstruct only the requested window, preserving native sample ticks."""
    with path.open("rb") as stream:
        data = stream.read(_HEADER.size)
        if len(data) != _HEADER.size:
            raise RigError("Incomplete Logic 8 header")
        magic, version, kind, initial, start, end, count = _HEADER.unpack(data)
        if (magic, version, kind) != (b"<SALEAE>", 0, 0):
            raise RigError("Expected Saleae digital binary v0")
        if initial > 1 or not np.isfinite([start, end]).all() or end <= start:
            raise RigError("Invalid Logic 8 capture interval or state")
        if path.stat().st_size != _HEADER.size + count * 8:
            raise RigError("Incomplete Logic 8 transition data")
        if count > 4_000_000:
            raise RigError("Too many transitions. Reduce rate or capture duration")
        times = np.fromfile(stream, dtype="<f8", count=count)
    if (
        len(times) != count
        or not np.isfinite(times).all()
        or (count and (times[0] < start or times[-1] > end))
    ):
        raise RigError("Invalid Logic 8 timestamps")
    ticks = np.rint((times - start) * rate).astype(np.int64)
    if np.any(np.diff(ticks) <= 0):
        raise RigError("Unordered or unresolved Logic 8 edges")
    return start, end, initial, ticks


def decode(path, rate, points, burst):
    return aligned([transitions(path, rate)], rate, points, burst)[0]


def aligned(channels, rate, points, burst):
    start, _, initial, ticks = channels[0]
    if any(begin != start for begin, _, _, _ in channels):
        raise RigError("Logic 8 channel origins differ")
    offset = 0
    if burst:
        if initial or not len(ticks) or ticks[0] < 1:
            raise RigError("Expected idle Low then rising edge on Logic 8")
        offset = max(0, int(ticks[0]) - points // 8)
        if ticks[-1] >= offset + points:
            raise RigError("Logic 8 burst exceeds window. Increase points")
    if any(
        round((end - start) * rate) + 1 < offset + points for _, end, _, _ in channels
    ):
        raise RigError("Logic 8 capture shorter than requested window")
    indices = np.arange(offset, offset + points)
    return [
        Wave((np.searchsorted(t, indices, side="right") & 1) ^ level, rate, "bit")
        for _, _, level, t in channels
    ]


@contextmanager
def session(port):
    from saleae import automation as api

    integer(port, 1, 65535)
    with api.Manager.connect(port=port, connect_timeout_seconds=5) as manager:
        devices = [
            d.device_id
            for d in manager.get_devices(include_simulation_devices=False)
            if d.device_type == api.DeviceType.LOGIC_8 and not d.is_simulation
        ]
        yield api, manager, devices


class Logic8:
    def __init__(self, api, manager, device_id, rate, points, log):
        self.api, self.manager, self.device_id = api, manager, device_id
        self.rate, self.points, self.log = rate, points, log

    def capture_bit(self, *, line, on_armed=None):
        return self.capture_lines([line], on_armed=on_armed)[0]

    def capture_lines(self, lines, *, on_armed=None):
        for line in lines:
            integer(line, 0, 7)
        config = self.api.LogicDeviceConfiguration(
            enabled_digital_channels=lines, digital_sample_rate=self.rate
        )
        mode = self.api.CaptureConfiguration(capture_mode=self.api.ManualCaptureMode())
        with (
            TemporaryDirectory() as folder,
            self.manager.start_capture(
                device_id=self.device_id,
                device_configuration=config,
                capture_configuration=mode,
            ) as capture,
        ):
            try:
                # Manual acquisition brackets the stimulus. No unbounded trigger wait.
                if on_armed is not None:
                    time.sleep(0.05)
                    on_armed()
                time.sleep(0.05 + self.points / self.rate)
            finally:
                capture.stop()
            # Export each channel from the same stopped capture; filenames differ by Logic version.
            channels = []
            for line in lines:
                dest = Path(folder) / str(line)
                dest.mkdir()
                capture.export_raw_data_binary(str(dest), digital_channels=[line])
                files = list(dest.glob("*.bin"))
                if len(files) != 1:
                    raise RigError("Expected a single digital channel export")
                channels.append(transitions(files[0], self.rate))
            waves = aligned(channels, self.rate, self.points, on_armed is not None)
            self.log(
                dict(
                    device="logic8",
                    lines=lines,
                    rate_hz=self.rate,
                    points=self.points,
                    rising_edges=[w.rising_edges for w in waves],
                )
            )
            return waves


@contextmanager
def logic8(log, *, device_id, port=10430, rate_hz=50_000_000, points=100_000):
    integer(rate_hz, 1, 100_000_000)
    integer(points, 16, 1_000_000)
    if points > rate_hz:
        raise ValueError("Logic 8 window must be <= 1 second")
    with session(port) as (api, manager, devices):
        if not device_id or device_id not in devices:
            raise RigError("Physical Logic 8 device_id not found")
        yield {"logic": Logic8(api, manager, device_id, rate_hz, points, log)}
