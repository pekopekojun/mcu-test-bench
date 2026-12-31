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
    for pin in (0, 1, 4, 5, 10, 11, 16, 17, 18, 19):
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

def register(reg, value):
    global target
    if not (0 <= reg <= 255 and 0 <= value <= 255):
        raise ValueError("register bounds")
    if target is None:
        mem[:] = bytes(256)
        mem[reg] = value
        target = machine.I2CTarget(0, addr=0x50, scl=Pin(5), sda=Pin(4),
                                   mem=mem, mem_addrsize=8)
    else:
        mem[reg] = value
    return True

def handle(op, args):
    if op == "hello":
        return {"api": 1, "uid": binascii.hexlify(machine.unique_id()).decode(),
                "target_i2c": hasattr(machine, "I2CTarget")}
    if op == "release":
        return release()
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
