"""PC-side bench. No physical I/O unless a pico-* bench and port are selected."""

from .limits import valid_spi, valid_uart, MAX_SPI_BYTES, MAX_UART_CHARS
import json
import secrets
import time
import threading

PICO_FW = "2.1.0"


class RigError(RuntimeError):
    """Invalid bench observation. Do not classify this as a DUT defect."""


class UsbLink:
    def __init__(self, port):
        import serial

        self.io = serial.Serial(port, 115200, timeout=0.1, write_timeout=1)
        self.io.reset_input_buffer()
        self.seq = secrets.randbelow(1_000_000)
        self.first = self.seq + 1
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.worker = None
        self.failure = None

    def monitor(self):
        if self.worker is None:
            self.worker = threading.Thread(target=self._heartbeat, daemon=True)
            self.worker.start()

    def _heartbeat(self):
        while not self.stop.wait(5):
            try:
                with self.lock:
                    if self.stop.is_set():
                        return
                    if self._exchange("heartbeat") is not True:
                        raise RigError("Invalid heartbeat")
            except Exception as exc:
                self.failure = exc
                return

    def call(self, op, **args):
        with self.lock:
            if self.failure and op != "release":
                raise RigError("Pico heartbeat failed") from self.failure
            return self._exchange(op, **args)

    def _exchange(self, op, **args):
        self.seq += 1
        packet = {"seq": self.seq, "op": op, "args": args}
        wire = b"@" + json.dumps(packet, separators=(",", ":")).encode() + b"\n"
        self.io.write(wire)
        deadline = time.monotonic() + (25 if op == "sequence" else 2)
        data = bytearray()
        while time.monotonic() < deadline:
            data.extend(self.io.read_until(b"\n", 512))
            if len(data) > 1024:
                raise RigError("Oversize message from Pico")
            if not data.endswith(b"\n"):
                continue
            if data.startswith(b"@"):
                reply = json.loads(data[1:])
                seq = reply.get("seq")
                if type(seq) is int and self.first <= seq < self.seq:
                    data.clear()  # late reply to a call that already timed out
                    continue
                if seq != self.seq:
                    raise RigError(f"Unexpected sequence number for {op}")
                if "error" in reply:
                    raise RigError(f"{op}: {reply['error']}")
                return reply["value"]
            data.clear()  # REPL/start-up banner
        raise RigError(f"No Pico reply for {op}. Check firmware and USB CDC.")

    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join()
        self.io.close()


class SimLink:
    """Two examples of a DUT's observable behaviour. No timing or electrical model."""

    def __init__(self, family, inject):
        self.family, self.inject = family, inject
        self.edges = 0
        self.mem = {}

    def call(self, op, **a):
        if op == "hello":
            return {
                "fw": PICO_FW,
                "api": 2,
                "build": "RPI_PICO2",
                "uid": "sim-" + self.family,
                "target_i2c": True,
            }
        if op == "release":
            self.mem.clear()
            return True
        if op == "burst":
            n = a["count"]
            self.edges += n - int(self.inject == "lost-edge")
            if self.inject == "open-wire":
                return 0
            return sum(2 << (2 * i) for i in range(n))
        if op == "register":
            self.mem[a["reg"]] = a["value"]
            return True
        if op != "line":
            raise RigError(f"Unexpected operation {op}")
        line = a["text"]
        if line == "VERSION?":
            return "V:sim-1"
        if self.family == "a":
            if line == "PING":
                return "PONG"
            if line == "CLR":
                self.edges = 0
                return "OK"
            if line == "COUNT?":
                return str(self.edges)
            if line.startswith("RD "):
                _, addr, reg = line.split()
                if int(addr, 16) != 0x50:
                    return "NACK"
                return "%02X" % self.mem.get(int(reg, 16), 0)
            return "ERR"
        if line == "HELLO":
            return "READY"
        if line == "C=0":
            self.edges = 0
            return "ACK"
        if line == "C?":
            return f"C={self.edges}"
        if line.startswith("READ,"):
            _, addr, reg = line.split(",")
            if int(addr) != 80:
                return "NO_ACK"
            return "D=%d" % self.mem.get(int(reg), 0)
        return "ERROR"

    def close(self):
        pass


class Bench:
    def __init__(self, link, log):
        self.link = link
        self.log = log
        self.hello = self.call("hello")
        if self.hello.get("api") != 2 or self.hello.get("build") != "RPI_PICO2":
            raise RigError("Expected Pico 2 Arm with pico/main.py (API 2).")

        if self.hello.get("fw") != PICO_FW:
            raise RigError(
                f"Expected pico/main.py {PICO_FW}, got {self.hello.get('fw')!r}"
            )
        if isinstance(link, UsbLink):
            link.monitor()

    def call(self, op, **args):
        event = {"op": op, "args": args, "host_ns": time.time_ns()}
        try:
            event["reply"] = self.link.call(op, **args)
            return event["reply"]
        except Exception as exc:
            event["error"] = repr(exc)
            raise
        finally:
            self.log(event)

    def pulse(self, *, hz, count):
        if (
            type(count) is not int
            or type(hz) is not int
            or not (1 <= count <= 16 and 1000 <= hz <= 20000)
        ):
            raise ValueError("PoC: count=1..16, hz=1000..20000, integer")
        samples = self.call("burst", hz=hz, count=count)
        expected = int("10" * count, 2)
        if samples != expected:
            raise RigError(
                f"GP11 feedback {samples:#x}, expected {expected:#x}. Check wiring."
            )
        return samples

    def set_register(self, reg, value):
        if not self.hello["target_i2c"]:
            raise RigError("machine.I2CTarget required on Pico")
        if not 0 <= reg < 256 or not 0 <= value < 256:
            raise ValueError("Register and value must be bytes")
        self.call("register", reg=reg, value=value)

    def line(self, text):
        if not valid_uart(text):
            raise ValueError(f"1..{MAX_UART_CHARS} printable ASCII characters")
        return self.call("line", text=text)

    def spi(self, data):
        if not valid_spi(data):
            raise ValueError(f"SPI frame size must be 1..{MAX_SPI_BYTES} bytes")
        return bytes.fromhex(self.call("spi", hexdata=data.hex()))


class Dut:
    """Map board-specific ASCII commands into a common test vocabulary."""

    def __init__(self, bench, family):
        if family not in ("a", "b"):
            raise ValueError(family)
        self.io = bench
        self.a = family == "a"

    def ping(self):
        return self.io.line("PING" if self.a else "HELLO") == (
            "PONG" if self.a else "READY"
        )

    def rejects_invalid(self):
        return self.io.line("BAD!") == ("ERR" if self.a else "ERROR")

    def clear_count(self):
        reply = self.io.line("CLR" if self.a else "C=0")
        if reply != ("OK" if self.a else "ACK"):
            raise AssertionError(f"Counter reset rejected: {reply!r}")

    def count(self):
        reply = self.io.line("COUNT?" if self.a else "C?")
        if not self.a:
            if not reply.startswith("C="):
                raise AssertionError(f"Invalid reply: {reply!r}")
            reply = reply[2:]
        if not reply.isdecimal():
            raise AssertionError(f"Invalid pulse count: {reply!r}")
        return int(reply)

    def read_i2c(self, addr, reg):
        if self.a:
            r = self.io.line(f"RD {addr:02X} {reg:02X}")
            if r == "NACK":
                return None
            if len(r) != 2 or any(c not in "0123456789abcdefABCDEF" for c in r):
                raise AssertionError(f"Invalid I2C reply: {r!r}")
            return int(r, 16)
        r = self.io.line(f"READ,{addr},{reg}")
        if r == "NO_ACK":
            return None
        if not r.startswith("D=") or not r[2:].isdecimal():
            raise AssertionError(f"Invalid I2C reply: {r!r}")
        return int(r[2:])
