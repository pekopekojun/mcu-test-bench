"""MicroPython rp2 (v1.27 API). Logic-level bench only, no power stage attached."""
import binascii
import json
import machine
from machine import Pin, UART, SPI
import rp2
import sys
import time

uart = spi = cs = target = sm = None
mem = bytearray(256)

@rp2.asm_pio(set_init=rp2.PIO.OUT_LOW, in_shiftdir=rp2.PIO.SHIFT_LEFT)
def pulse_feedback():
    wrap_target()
    pull(block)
    mov(x, osr)
    mov(isr, null)
    label("cycle")
    set(pins, 1) [2]   # 3 ticks
    in_(pins, 1) [1]   # 2 ticks, sample GP11 while high
    set(pins, 0) [2]   # 3 ticks
    in_(pins, 1)       # 1 tick, sample GP11 while low
    jmp(x_dec, "cycle")  # 1 tick
    push(block)
    wrap()

def release():
    global uart, spi, cs, target, sm
    if sm is not None:
        sm.active(0)
        sm = None
    if target is not None:
        target.deinit()
        target = None
    if cs is not None:
        cs.value(1)
        cs = None
    if spi is not None:
        spi.deinit()
        spi = None
    if uart is not None:
        uart.deinit()
        uart = None
    mem[:] = bytes(256)
    for pin in (0, 1, 4, 5, 8, 10, 11, 16, 17, 18, 19):
        Pin(pin, Pin.IN, None)
    return True

def burst(hz, count):
    global sm
    if not (1000 <= hz <= 20000 and 1 <= count <= 16):
        raise ValueError("burst bounds")
    if sm is not None:
        sm.active(0)
    out_pin = Pin(10, Pin.OUT, value=0)
    feedback = Pin(11, Pin.IN, Pin.PULL_DOWN)
    sm = rp2.StateMachine(0, pulse_feedback, freq=10*hz,
                          set_base=out_pin, in_base=feedback)
    try:
        sm.put(count-1)
        sm.active(1)
        start = time.ticks_ms()
        while not sm.rx_fifo():
            if time.ticks_diff(time.ticks_ms(), start) > 100:
                raise RuntimeError("PIO timeout")
        return sm.get() & 0xffffffff
    finally:
        sm.active(0)
        Pin(10, Pin.OUT, value=0)

def line(text):
    global uart
    if not 1 <= len(text) <= 64 or any(ord(c) < 32 or ord(c) > 126 for c in text):
        raise ValueError("line bounds")
    if uart is None:
        uart = UART(0, 115200, bits=8, parity=None, stop=1,
                    tx=Pin(0), rx=Pin(1), timeout=10, timeout_char=5)
        if uart.any():
            uart.read()
    if uart.any():
        raise RuntimeError("Unexpected UART data")
    data = text.encode() + b"\n"
    if uart.write(data) != len(data):
        raise RuntimeError("UART write incomplete")
    start = time.ticks_ms()
    reply = bytearray()
    while time.ticks_diff(time.ticks_ms(), start) < 150 and len(reply) < 128:
        chunk = uart.read(1)
        if chunk:
            reply.extend(chunk)
            if chunk == b"\n":
                return bytes(reply).rstrip(b"\r\n").decode()
    raise RuntimeError("Missing or incomplete DUT line")

def spi_transfer(hexdata):
    global spi, cs
    tx = binascii.unhexlify(hexdata)
    if not 1 <= len(tx) <= 64:
        raise ValueError("SPI bounds")
    if spi is None:
        cs = Pin(17, Pin.OUT, value=1)
        spi = SPI(0, baudrate=500000, polarity=0, phase=0, bits=8,
                  sck=Pin(18), mosi=Pin(19), miso=Pin(16))
    rx = bytearray(len(tx))
    cs.value(0)
    try:
        spi.write_readinto(tx, rx)
    finally:
        cs.value(1)
    return binascii.hexlify(rx).decode()

# SM1: one start, 8 data (LSB first), even parity, stop, two idle bits.
@rp2.asm_pio(out_init=rp2.PIO.OUT_HIGH, out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def uart_bits():
    pull(block)
    mov(x, osr)
    pull(block)
    label("bit")
    out(pins, 1) [6]
    jmp(x_dec, "bit")
    push(block)

# SM2: side-set bits [SCK, /CS] on GP18, GP17. Mode 0, MSB first.
@rp2.asm_pio(out_init=rp2.PIO.OUT_LOW, out_shiftdir=rp2.PIO.SHIFT_LEFT,
             sideset_init=(rp2.PIO.OUT_HIGH, rp2.PIO.OUT_LOW))
def spi_bits():
    pull(block).side(1)
    mov(x, osr).side(1)
    pull(block).side(1)
    label("bit")
    out(pins, 1).side(0) [1]
    jmp(x_dec, "bit").side(2) [1]
    nop().side(0)
    push(block).side(1)

def transmit(engine, count, word):
    try:
        engine.put(count - 1)
        engine.put(word)
        engine.active(1)
        start = time.ticks_ms()
        while not engine.rx_fifo():
            if time.ticks_diff(time.ticks_ms(), start) > 100:
                raise RuntimeError("fault PIO timeout")
        engine.get()
        return True
    finally:
        engine.active(0)

def uart_frame(value, error):
    if type(value) is not int or not 0 <= value <= 255 or error not in ("none", "parity", "framing"):
        raise ValueError("UART frame")
    parity = 0
    for i in range(8):
        parity ^= (value >> i) & 1
    if error == "parity":
        parity ^= 1
    stop = 0 if error == "framing" else 1
    word = (value << 1) | (parity << 9) | (stop << 10) | (3 << 11)
    tx = Pin(8, Pin.OUT, value=1)
    try:
        engine = rp2.StateMachine(1, uart_bits, freq=115200*8, out_base=tx)
        return transmit(engine, 13, word)
    finally:
        Pin(8, Pin.OUT, value=1)

def spi_frame(hexdata, clock_bits):
    global spi, cs
    data = binascii.unhexlify(hexdata)
    if not 1 <= len(data) <= 4 or type(clock_bits) is not int or not 1 <= clock_bits <= 8*len(data):
        raise ValueError("SPI frame")
    if spi is not None:
        spi.deinit()
        spi = cs = None
        Pin(16, Pin.IN, None)
    word = int.from_bytes(data, "big") << (32 - 8*len(data))
    select = Pin(17, Pin.OUT, value=1)
    Pin(18, Pin.OUT, value=0)
    try:
        engine = rp2.StateMachine(2, spi_bits, freq=2000000,
                                  out_base=Pin(19), sideset_base=select)
        return transmit(engine, clock_bits, word)
    finally:
        Pin(17, Pin.OUT, value=1)
        Pin(18, Pin.OUT, value=0)
        Pin(19, Pin.OUT, value=0)

def i2c_online(enabled):
    global target
    if not hasattr(machine, "I2CTarget") or type(enabled) is not bool:
        raise ValueError("I2CTarget required, expected bool")
    if enabled and target is None:
        target = machine.I2CTarget(0, addr=0x50, scl=Pin(5), sda=Pin(4),
                                   mem=mem, mem_addrsize=8)
    elif not enabled and target is not None:
        target.deinit()
        target = None
        Pin(4, Pin.IN, None)
        Pin(5, Pin.IN, None)
    return True

def i2c_reply(reg, hexdata):
    data = binascii.unhexlify(hexdata)
    if type(reg) is not int or not 0 <= reg < 256 or not 1 <= len(data) <= 256-reg:
        raise ValueError("I2C register range")
    mem[reg:reg+len(data)] = data
    return i2c_online(True)


def register(reg, value):
    if not (0 <= reg <= 255 and 0 <= value <= 255):
        raise ValueError("register bounds")
    mem[reg] = value
    return i2c_online(True)

def handle(op, args):
    if op == "hello":
        return {"api": 1, "uid": binascii.hexlify(machine.unique_id()).decode(),
                "faults": 1, "target_i2c": hasattr(machine, "I2CTarget")}
    if op == "release":
        return release()
    if op == "uart_frame":
        return uart_frame(args["value"], args["error"])
    if op == "spi_frame":
        return spi_frame(args["hexdata"], args["clock_bits"])
    if op == "i2c_reply":
        return i2c_reply(args["reg"], args["hexdata"])
    if op == "i2c_online":
        return i2c_online(args["enabled"])
    if op == "burst":
        return burst(args["hz"], args["count"])
    if op == "line":
        return line(args["text"])
    if op == "spi":
        return spi_transfer(args["hexdata"])
    if op == "register":
        return register(args["reg"], args["value"])
    raise ValueError("unknown operation")

def serve():
    release()
    try:
        while True:
            raw = sys.stdin.readline()
            if not raw.startswith("@"):
                continue
            seq = -1
            try:
                req = json.loads(raw[1:])
                seq = req["seq"]
                result = {"seq": seq, "value": handle(req["op"], req["args"])}
            except Exception as exc:
                release()
                result = {"seq": seq, "error": repr(exc)}
            print("@" + json.dumps(result))
    finally:
        release()

if __name__ == "__main__":
    serve()
