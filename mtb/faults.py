"""Bounded single-frame stimuli. The DUT reports errors over a separate channel."""

from contextlib import contextmanager

from .bench import RigError, SimLink


class FaultInjector:
    def __init__(self, bench):
        self.bench = bench
        self.offline = False

    def _send(self, op, **args):
        if op.startswith("i2c_") and not self.bench.hello["target_i2c"]:
            raise RigError("machine.I2CTarget required on Pico")
        if self.bench.call(op, **args) is not True:
            raise RigError(f"{op} was not acknowledged")

    def uart_frame(self, *, value, error="none"):
        if (
            type(value) is not int
            or not 0 <= value <= 255
            or error not in ("none", "parity", "framing")
        ):
            raise ValueError("Expected a byte and none/parity/framing")
        self._send("uart_frame", value=value, error=error)

    def spi_frame(self, *, data, clock_bits=None):
        if not isinstance(data, bytes) or not 1 <= len(data) <= 4:
            raise ValueError("Expected 1..4 bytes")
        if clock_bits is None:
            clock_bits = 8 * len(data)
        if type(clock_bits) is not int or not 1 <= clock_bits <= 8 * len(data):
            raise ValueError("Invalid SPI clock count")
        self._send("spi_frame", hexdata=data.hex(), clock_bits=clock_bits)

    def i2c_reply(self, *, register, data):
        if self.offline:
            raise RigError("I2C target disconnected")
        if (
            type(register) is not int
            or not 0 <= register < 256
            or not isinstance(data, bytes)
            or not 1 <= len(data) <= 256 - register
        ):
            raise ValueError("Invalid I2C register range")
        self._send("i2c_reply", reg=register, hexdata=data.hex())

    @contextmanager
    def i2c_address_nack(self):
        if self.offline:
            raise RigError("Already disconnected")
        self._send("i2c_online", enabled=False)
        self.offline = True
        try:
            yield
        finally:
            self._send("i2c_online", enabled=True)
            self.offline = False


class SimPico(SimLink):
    """Reference DUT A. Model the diagnostic mailbox, not the physical signal."""

    def __init__(self, family):
        super().__init__(family, "none")
        self.events = {}
        self.virtual = None
        self.levels = {}
        self.pwm_pin = None
        self.online = False

    def call(self, op, **args):
        handler = getattr(self, "_op_" + op, None)
        if op not in ("hello", "virtual"):
            self._check_conflicts(op, args.get("pin"))
        if handler is None:
            return super().call(op, **args)
        return handler(op, args)

    def _check_conflicts(self, op, pin):
        if self.virtual == "spi" and op in ("spi", "spi_frame"):
            raise RigError("SPI target active")
        if self.virtual in ("ab", "hall") and (
            op == "sequence" or pin in range(12, 16)
        ):
            raise RigError("Rotating output active")
        if (
            op not in ("release", "burst", "sequence", "pwm_stop")
            and pin is not None
            and pin == self.pwm_pin
        ):
            raise RigError("stop PWM first")

    def _op_hello(self, op, args):
        return dict(super().call(op), faults=1, io=1, virtual=1)

    def _op_virtual(self, op, args):
        mode = args["mode"]
        if mode == "received":
            if self.virtual != "spi":
                raise RigError("Arm SPI first")
            return None
        if self.virtual and mode != "stop":
            raise RigError("Peripheral busy")
        if mode in ("ab", "hall") and self.pwm_pin in range(12, 16):
            raise RigError("PWM active")
        self.virtual = None if mode == "stop" else mode
        return True

    def _op_release(self, op, args):
        self.virtual = None
        self.events.clear()
        self.levels.clear()
        self.online = False
        self.pwm_pin = None
        return super().call(op)

    def _op_burst(self, op, args):
        if self.pwm_pin in (10, 11):
            raise RigError("stop PWM on GP10/11 first")
        self.levels.pop(11, None)
        self.levels[10] = 0
        return super().call(op, **args)

    def _op_sequence(self, op, args):
        if self.pwm_pin in range(12, 16):
            raise RigError("PWM active")
        for i in range(4):
            self.levels[12 + i] = (args["steps"][-1][0] >> i) & 1
        return True

    def _op_pwm_stop(self, op, args):
        pin = args.get("pin")
        if self.pwm_pin not in (None, pin):
            raise RigError("different PWM active")
        self.pwm_pin = None
        return True

    def _op_pwm_start(self, op, args):
        pin = args.get("pin")
        if self.pwm_pin is not None:
            raise RigError("only one PWM")
        self.levels.pop(pin, None)
        self.pwm_pin = pin
        return True

    def _op_gpio_write(self, op, args):
        pin = args.get("pin")
        self.levels[pin] = args.get("level", 0)
        return True

    def _op_gpio_read(self, op, args):
        pin = args.get("pin")
        self.levels.pop(pin, None)
        if op == "gpio_hiz":
            return True
        # TP17 fixture: GP20 drives GP21 and GP26.
        if pin == 21 and 20 in self.levels:
            return self.levels[20]
        raise RigError("No simulated digital input")

    def _op_adc(self, op, args):
        pin = args.get("pin")
        if pin == 26 and 20 in self.levels:
            return self.levels[20] * 65535
        raise RigError("No simulated ADC input")

    def _op_spi(self, op, args):
        return args["hexdata"]

    def _op_register(self, op, args):
        self.online = True
        return super().call(op, **args)

    def _op_uart_frame(self, op, args):
        self.events["UART?"] = (
            "OK:{:02X}".format(args["value"])
            if args["error"] == "none"
            else args["error"].upper()
        )
        return True

    def _op_spi_frame(self, op, args):
        data = bytes.fromhex(args["hexdata"])
        bits = args["clock_bits"]
        if bits != 16:
            result = "SHORT" if bits < 16 else "LONG"
        elif data[0] ^ data[1] != 255:
            result = "BAD_DATA"
        else:
            result = f"OK:{data[0]:02X}"
        self.events["SPI?"] = result
        return True

    def _op_i2c_reply(self, op, args):
        self.mem.update(enumerate(bytes.fromhex(args["hexdata"]), args["reg"]))
        self.online = True
        return True

    def _op_i2c_online(self, op, args):
        self.online = args["enabled"]
        return True

    def _op_line(self, op, args):
        # TP19 models the GP0-to-GP1 jumper for the loopback probe.
        if args["text"] == "PICO0123":
            return args["text"]
        if self.family != "a":
            return super().call(op, **args)
        cmd = args["text"]
        if cmd in ("UART?", "SPI?"):
            return self.events.pop(cmd, "NONE")
        if cmd == "SAMPLE?":
            if not self.online:
                return "NACK"
            value = self.mem.get(0x10, 0)
            return "INVALID" if value == 255 else f"OK:{value:02X}"
        if cmd.startswith("RD ") and not self.online:
            return "NACK"
        return super().call(op, **args)

    _op_pulse = _op_gpio_write
    _op_gpio_hiz = _op_gpio_read
