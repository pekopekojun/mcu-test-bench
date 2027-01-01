"""Simulated Pico link: command conflicts and the replies of a reference DUT."""

from .bench import PICO_FW, RigError


class SimPico:
    """Answer like pico/main.py with reference DUT A. Not the physical signal."""

    def __init__(self):
        self.edges = 0
        self.mem = {}
        self.uart_jumper = None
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
            raise RigError(f"Unexpected operation {op}")
        return handler(op, args)

    def close(self):
        """Same interface as UsbLink. Nothing to close."""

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
        return {
            "fw": PICO_FW,
            "api": 2,
            "build": "RPI_PICO2",
            "uid": "sim-a",
            "target_i2c": True,
            "faults": 1,
            "io": 1,
            "virtual": 1,
        }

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
        self.mem.clear()
        return True

    def _op_burst(self, op, args):
        if self.pwm_pin in (10, 11):
            raise RigError("stop PWM on GP10/11 first")
        self.levels.pop(11, None)
        self.levels[10] = 0
        self.edges += args["count"]
        return sum(2 << (2 * i) for i in range(args["count"]))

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
        self.mem[args["reg"]] = args["value"]
        return True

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
        if self.uart_jumper is not None:
            return self.uart_jumper.transfer(args["text"])
        cmd = args["text"]
        if cmd in ("UART?", "SPI?"):
            return self.events.pop(cmd, "NONE")
        if cmd == "SAMPLE?":
            if not self.online:
                return "NACK"
            value = self.mem.get(0x10, 0)
            return "INVALID" if value == 255 else f"OK:{value:02X}"
        if cmd.startswith("RD "):
            _, addr, reg = cmd.split()
            if not self.online or int(addr, 16) != 0x50:
                return "NACK"
            return "%02X" % self.mem.get(int(reg, 16), 0)
        if cmd == "VERSION?":
            return "V:sim-1"
        if cmd == "PING":
            return "PONG"
        if cmd == "CLR":
            self.edges = 0
            return "OK"
        if cmd == "COUNT?":
            return str(self.edges)
        return "ERR"

    _op_pulse = _op_gpio_write
    _op_gpio_hiz = _op_gpio_read
