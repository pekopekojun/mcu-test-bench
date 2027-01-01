"""One immutable capture feeds both assertions and evidence."""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .bench import RigError


@dataclass(frozen=True)
class PWM:
    frequency_hz: float
    duty_percent: float
    cycles: int


@dataclass(frozen=True)
class Wave:
    samples: np.ndarray
    rate_hz: float
    unit: str = "V"

    def __post_init__(self):
        data = np.array(self.samples, dtype=float, copy=True)
        if (
            data.ndim != 1
            or data.size < 2
            or not np.isfinite(data).all()
            or not math.isfinite(self.rate_hz)
            or self.rate_hz <= 0
        ):
            raise RigError("Invalid waveform or sampling rate")
        data.flags.writeable = False
        object.__setattr__(self, "samples", data)

    @property
    def rising_edges(self) -> int:
        if self.unit != "bit":
            raise ValueError("Requires a digital capture")
        return int(np.count_nonzero(np.diff(self.samples) > 0))

    def pwm(self, *, threshold: float, hysteresis: float = 0) -> PWM:
        """Average complete rising-to-rising cycles, ignoring partial ends."""
        if (
            not math.isfinite(threshold)
            or not math.isfinite(hysteresis)
            or hysteresis < 0
        ):
            raise ValueError("Invalid PWM threshold or hysteresis")
        high = None
        rising, falling = [], []
        for index, value in enumerate(self.samples):
            if value > threshold + hysteresis / 2:
                if high is False:
                    rising.append(index)
                high = True
            elif value < threshold - hysteresis / 2:
                if high and rising:
                    falling.append(index)
                high = False
        if len(rising) < 3:
            raise RigError(
                "Need at least two complete cycles. Check time base and levels."
            )
        periods = np.diff(rising)
        widths = np.array(falling[: len(periods)]) - rising[:-1]
        if min(periods) < 10 or min(widths) < 2 or min(periods - widths) < 2:
            raise RigError("Insufficient samples or unexpected glitches")
        return PWM(
            float(self.rate_hz / periods.mean()),
            float(100 * widths.sum() / periods.sum()),
            len(periods),
        )

    def save(self, folder: Path, name: str, *, caption: str | None = None):
        """Save samples and plot. TP reports use caption as the image description."""
        from matplotlib.figure import Figure

        folder.mkdir(parents=True, exist_ok=True)
        seconds = np.arange(self.samples.size) / self.rate_hz
        np.savetxt(
            folder / f"{name}.csv",
            np.column_stack((seconds, self.samples)),
            delimiter=",",
            header=f"time_s,value_{self.unit}",
            comments="",
        )
        fig = Figure(figsize=(9, 3.8), layout="constrained")
        ax = fig.subplots()
        ax.plot(
            seconds * 1e6,
            self.samples,
            drawstyle="steps-post" if self.unit == "bit" else "default",
        )
        ax.set(
            xlabel="Time from first sample (us)",
            ylabel=self.unit,
            title=f"{name}   |   {self.rate_hz:g} Sa/s",
        )
        ax.grid(alpha=0.3)
        fig.savefig(folder / f"{name}.png")
