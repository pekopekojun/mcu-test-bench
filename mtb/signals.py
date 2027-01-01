"""Named channels sharing one acquisition and sample clock."""

import numpy as np

from .bench import RigError

from .expectations import expect_equal
from .sources import integer


def edges(wave, rising=True):
    return np.flatnonzero(np.diff(wave.samples) == (1 if rising else -1)) + 1


def paired(starts, ends):
    # Ignore intervals truncated at the capture boundaries.
    indices = np.searchsorted(ends, starts, side="left")
    valid = indices < len(ends)
    if not valid.any() or len(set(indices[valid])) != sum(valid):
        raise RigError("Missing or ambiguous edge pairs")
    return ends[indices[valid]] - starts[valid]


from dataclasses import dataclass


@dataclass(frozen=True)
class Timing:
    count: int
    min_us: float
    max_us: float
    mean_us: float
    std_us: float
    jitter_us: float


def stats(samples_ns):
    v = np.asarray(samples_ns) / 1000
    if not len(v):
        raise RigError("No complete samples")
    return Timing(
        len(v), *[float(x) for x in (v.min(), v.max(), v.mean(), v.std(), np.ptp(v))]
    )


class Traces:
    def __init__(self, waves):
        if not waves or len({(w.samples.size, w.rate_hz) for w in waves.values()}) != 1:
            raise RigError("Unaligned acquisition")
        self.waves = waves
        self.rate_hz = next(iter(waves.values())).rate_hz

    def __getitem__(self, name):
        return self.waves[name]

    def measure_delay(self, trigger, response, *, repeat=1):
        starts = edges(self[trigger])
        ends = edges(self[response])
        if (
            len(starts) != len(ends)
            or len(starts) < integer(repeat, 1, 10000000)
            or np.any(ends < starts)
            or np.any(ends[:-1] >= starts[1:])
        ):
            raise RigError("Missing, truncated or ambiguous response")
        return stats((ends - starts) * 1e9 / self.rate_hz)

    def measure_width(self, name, *, high=True):
        return stats(self.widths_ns(name, high=high))

    def measure_period(self, name):
        return stats(np.diff(edges(self[name])) * 1e9 / self.rate_hz)

    def widths_ns(self, name, *, high=True):
        w = self[name]
        return paired(edges(w, high), edges(w, not high)) * 1e9 / self.rate_hz

    def jitter_ns(self, name):
        periods = np.diff(edges(self[name]))
        if len(periods) < 2:
            raise RigError("Need two complete periods")
        return float(np.ptp(periods) * 1e9 / self.rate_hz)

    def delays_ns(self, source, destination):
        return (
            paired(edges(self[source]), edges(self[destination])) * 1e9 / self.rate_hz
        )

    def phase_deg(self, source, destination):
        periods = np.diff(edges(self[source]))
        if not len(periods):
            raise RigError("Need one complete reference period")
        return float(
            self.delays_ns(source, destination).mean()
            * self.rate_hz
            * 360
            / 1e9
            / periods.mean()
            % 360
        )

    def deadtimes_ns(self, source, destination):
        a, b = self[source], self[destination]
        if np.any((a.samples == 1) & (b.samples == 1)):
            # Shoot-through is a DUT defect, not an invalid bench observation.
            expect_equal(
                actual=int(np.count_nonzero((a.samples == 1) & (b.samples == 1))),
                expected=0,
                unit="samples",
                description=f"{source} / {destination} overlap (both High)",
            )
        # Rising edges must alternate; otherwise an unmatched pulse can look
        # like a long dead time. A simultaneous handover measures zero.
        starts = edges(a)
        other = edges(b)
        order = np.argsort(np.concatenate((starts, other))) < len(starts)
        if np.any(order[:-1] == order[1:]):
            raise RigError("Non-alternating complementary signals")
        falling = edges(a, False)
        rising = edges(b)
        return paired(falling, rising) * 1e9 / self.rate_hz

    def deadtime_ns(self, a, b):
        return float(min(self.deadtimes_ns(a, b).min(), self.deadtimes_ns(b, a).min()))

    def save(self, folder, name, *, caption=None):
        from matplotlib.figure import Figure

        fig = Figure(figsize=(10, 2 + 1.4 * len(self.waves)), layout="constrained")
        axes = fig.subplots(len(self.waves), 1, sharex=True, squeeze=False)[:, 0]
        columns = []
        for ax, (label, wave) in zip(axes, self.waves.items()):
            t = np.arange(wave.samples.size) / self.rate_hz
            ax.step(t * 1e6, wave.samples, where="post")
            ax.set(ylabel=label, yticks=[0, 1], ylim=(-0.2, 1.2))
            ax.grid(alpha=0.25)
            columns.append(wave.samples)
        axes[-1].set_xlabel("Time (us)")
        fig.savefig(folder / f"{name}.png")
        np.savetxt(
            folder / f"{name}.csv",
            np.column_stack([t, *columns]),
            delimiter=",",
            header="time_s," + ",".join(self.waves),
            comments="",
        )


class LogicPort:
    def __init__(self, backend, mapping):
        self.backend, self.mapping, self.last = backend, mapping, None

    def measure_delay(self, *, trigger, response, repeat=1, on_armed=None):
        pair = self.capture(signals=[trigger, response], on_armed=on_armed)
        return pair.measure_delay(str(trigger), str(response), repeat=repeat)

    def _line(self, signal):
        if isinstance(signal, str):
            if signal not in self.mapping:
                raise RigError(f"Unknown logic signal {signal!r}. Check --dut signals")
            signal = self.mapping[signal]
        return integer(signal, 0, 15)

    def capture_bit(self, *, line, on_armed=None):
        self.last = None
        self.last = self.backend.capture_bit(line=self._line(line), on_armed=on_armed)
        return self.last

    def capture(self, *, signals, on_armed=None):
        self.last = None
        if not isinstance(signals, (tuple, list)) or not signals:
            raise ValueError("Specify a list of signals")
        lines = [self._line(s) for s in signals]
        names = [str(s) for s in signals]
        if len(set(lines)) != len(lines) or len(set(names)) != len(names):
            raise ValueError("Duplicate channels")
        if not hasattr(self.backend, "capture_lines"):
            raise RigError("Selected driver lacks simultaneous capture")
        waves = self.backend.capture_lines(lines, on_armed=on_armed)
        self.last = Traces(dict(zip(names, waves, strict=True)))
        return self.last


class ScopePort:
    def __init__(self, backend):
        self.backend, self.last = backend, None

    def __getattr__(self, name):
        return getattr(self.backend, name)

    def capture(self):
        self.last = None
        self.last = self.backend.capture()
        return self.last
