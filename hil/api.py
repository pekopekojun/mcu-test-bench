"""Public test vocabulary. Backends own routing, units are explicit at the call site."""

from typing import Callable, ContextManager, Literal, Protocol, runtime_checkable

from .wave import Wave


@runtime_checkable
class Scope(Protocol):
    def capture(self) -> Wave: ...


@runtime_checkable
class Logic(Protocol):
    def capture_bit(
        self, *, line: int, on_armed: Callable[[], None] | None = None
    ) -> Wave: ...


@runtime_checkable
class Generator(Protocol):
    def square(
        self, *, frequency_hz: float, duty_percent: float, low_v: float, high_v: float
    ) -> ContextManager: ...
    def dc(self, *, voltage_v: float) -> ContextManager: ...


@runtime_checkable
class Power(Protocol):
    def supply(self, *, voltage_v: float, current_limit_a: float) -> ContextManager: ...
    def measure_voltage_v(self) -> float: ...


@runtime_checkable
class UART(Protocol):
    def query(self, command: str) -> str: ...


@runtime_checkable
class SPI(Protocol):
    def transfer(self, data: bytes) -> bytes: ...


@runtime_checkable
class Pulses(Protocol):
    def send(self, *, frequency_hz: int, count: int) -> None: ...


@runtime_checkable
class RegisterDevice(Protocol):
    def set_register(self, reg: int, value: int) -> None: ...


@runtime_checkable
class Faults(Protocol):
    def uart_frame(
        self, *, value: int, error: Literal["none", "parity", "framing"] = "none"
    ) -> None: ...
    def spi_frame(self, *, data: bytes, clock_bits: int | None = None) -> None: ...
    def i2c_reply(self, *, register: int, data: bytes) -> None: ...
    def i2c_address_nack(self) -> ContextManager: ...


@runtime_checkable
class DebugProbe(Protocol):
    def read_register(self, name: str) -> int: ...
    def halt(self) -> None: ...
    def halted(self) -> ContextManager: ...
    def resume(self) -> None: ...
    def flash(self, path: str | None = None) -> None: ...
    def write_variable(
        self, name: str, value: int, *, signed: bool = False
    ) -> None: ...
    def reset(self) -> None: ...
    def read_memory(self, address: int, *, width: int = 32) -> int: ...
    def read_variable(self, name: str, *, signed: bool = False) -> int: ...


@runtime_checkable
class GPIO(Protocol):
    def high(self, name): ...
    def low(self, name): ...
    def hiz(self, name): ...
    def read(self, name) -> int: ...
    def pulse(self, name, *, width_us: int): ...


@runtime_checkable
class PWMOutput(Protocol):
    def start(self, name, *, frequency_hz: int, duty: int): ...
    def stop(self, name): ...


@runtime_checkable
class ADC(Protocol):
    def read_raw(self, name) -> int: ...
    def read_voltage(self, name) -> float: ...


ROLES = dict(
    gpio=GPIO,
    pwm=PWMOutput,
    adc=ADC,
    sequence=Callable,
    debug=DebugProbe,
    faults=Faults,
    scope=Scope,
    logic=Logic,
    awg=Generator,
    power=Power,
    uart=UART,
    spi=SPI,
    pulses=Pulses,
    i2c_device=RegisterDevice,
)
