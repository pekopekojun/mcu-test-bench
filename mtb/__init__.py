"""Compose independent instrument roles without model branches in the test plan."""

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import Callable

from .bench import RigError

from . import api
from .bridge import pico, simulated_bridge
from .debug import cmsisdap, jlink
from .dp100 import dp100 as open_dp100
from .logic8 import logic8 as open_logic8
from .rigol import dho, dp832
from .signals import LogicPort, ScopePort
from .sim import simulated_lab
from .wave import Wave as Wave


def open_ad3(log, **options):
    """Import the WaveForms binding only for rigs that use an AD3."""
    try:
        from .ad3 import ad3
    except ModuleNotFoundError as exc:
        if exc.name != "pydwf":
            raise
        raise RigError(
            "AD3 requires pydwf: python -m pip install -r requirements.txt"
        ) from exc
    return ad3(log, **options)


@dataclass(frozen=True)
class Driver:
    open: Callable
    hardware: bool = True


DRIVERS = {
    "cmsisdap": Driver(cmsisdap),
    "jlink": Driver(jlink),
    "alientek_dp100": Driver(open_dp100),
    "logic8": Driver(open_logic8),
    "ad3": Driver(open_ad3),
    "pico": Driver(pico),
    "rigol_dho": Driver(dho),
    "rigol_dp832": Driver(dp832),
    "sim": Driver(simulated_lab, False),
    "sim_pico": Driver(simulated_bridge, False),
}


class Lab:
    """Use lab.role(name) for additional capabilities registered by the project."""

    peripheral: api.Peripheral
    gpio: api.GPIO
    pwm: api.PWMOutput
    adc: api.ADC
    sequence: Callable
    debug: api.DebugProbe
    scope: api.Scope
    faults: api.Faults
    logic: LogicPort
    power: api.Power
    awg: api.Generator
    uart: api.UART
    spi: api.SPI
    pulses: api.Pulses
    i2c_device: api.RegisterDevice

    def __init__(self, providers):
        self._providers = providers

    def role(self, name):
        if name not in self._providers:
            raise RigError(f"Role '{name}' is missing in the selected rig")
        return self._providers[name]

    def __getattr__(self, name):
        if name in api.ROLES:
            return self.role(name)
        raise AttributeError(name)


@contextmanager
def connect(
    profile,
    *,
    hardware=False,
    log=lambda event: None,
    drivers=None,
    contracts=None,
    signals=None,
):
    """Open each named device once, validate all capabilities, unwind in reverse order."""
    registry = DRIVERS if drivers is None else drivers
    schemas = api.ROLES if contracts is None else contracts
    if set(profile) != {"devices", "roles"}:
        raise RigError("Rig requires devices and roles")
    devices, roles = profile["devices"], profile["roles"]
    if (
        not devices
        or set(devices) != set(roles.values())
        or not roles.keys() <= schemas.keys()
    ):
        raise RigError("Unknown role, missing device, or unused device")
    for name, config in devices.items():
        if hardware and any(str(v).startswith("YOUR_") for v in config.values()):
            raise RigError(f"Replace example identifiers for {name} before connecting")
        driver = registry.get(config.get("driver"))
        if not driver or driver.hardware != hardware:
            raise RigError(f"Check driver and --hardware selection for {name}")
    providers = {}
    with ExitStack() as stack:
        for name, config in devices.items():
            options = dict(config)
            key = options.pop("driver")
            log(dict(device=name, driver=key, options=options))
            opened = stack.enter_context(registry[key].open(log, **options))
            for role, device in roles.items():
                if device != name:
                    continue
                if role not in opened or not isinstance(opened[role], schemas[role]):
                    raise RigError(f"{name} cannot supply '{role}'")
                providers[role] = opened[role]
        if "logic" in providers:
            providers["logic"] = LogicPort(providers["logic"], signals or {})
        if "scope" in providers:
            instrument = providers["scope"]
            wrapper = ScopePort(instrument)
            for role, instance in providers.items():
                if instance is instrument:
                    providers[role] = wrapper
        yield Lab(providers)
