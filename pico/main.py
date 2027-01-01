"""Pico 2 (RP2350, Arm MicroPython), USB test bridge v2."""
from array import array
import binascii
import json
import machine
from machine import Pin, UART, SPI
import rp2
import sys
import time

def check_board(build):
    if build != "RPI_PICO2":
        raise RuntimeError("Use Raspberry Pi Pico 2 with RPI_PICO2 Arm MicroPython")
    return build

# Check before release() or any peripheral setup. Host tests import without serving.
if __name__ == "__main__":
    check_board(getattr(sys.implementation, "_build", None))
    rp2.PIO(2)
    if not hasattr(rp2, "DMA"):
        raise RuntimeError("rp2.DMA required")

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

# Dedicated test pins. GP12..15 form the synchronous output bank.
DIGITAL = (2, 3, 6, 7, 9, 10, 11, 12, 13, 14, 15, 20, 21, 22)
BANK = (12, 13, 14, 15)
ANALOG = (26, 27, 28)
pwm = pwm_pin = None

@rp2.asm_pio(set_init=rp2.PIO.OUT_LOW)
def one_pulse():
    pull(block)
    mov(x, osr)
    set(pins, 1)
    label("hold")
    jmp(x_dec, "hold")
    set(pins, 0)
    push(block)

@rp2.asm_pio(out_init=(rp2.PIO.OUT_LOW,) * 4, out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def timed_bank():
    pull(block)
    mov(y, osr)
    label("next_word")
    pull(block)
    out(pins, 4)
    out(x, 28)
    label("hold")
    jmp(x_dec, "hold")
    jmp(y_dec, "next_word") [1]
    push(block)  # Only signal after the last dwell, never stall on RX mid-sequence.

def run_words(engine, words, duration_us=0):
    # SM4 on PIO1 uses TX DREQ 8. Keep the array alive until DMA is closed.
    dma = None
    try:
        if duration_us:
            dma = rp2.DMA()
            ctrl = dma.pack_ctrl(size=2, inc_read=True, inc_write=False, treq_sel=8)
            dma.config(read=words, write=engine, count=len(words), ctrl=ctrl, trigger=True)
        else:
            engine.put(words[0])
        start = time.ticks_ms()
        engine.active(1)
        while not engine.rx_fifo():
            if time.ticks_diff(time.ticks_ms(), start) > 200 + duration_us//1000:
                raise RuntimeError("timing timeout")
        engine.get()
        if dma is not None and (dma.count or dma.unpack_ctrl(dma.ctrl)["ahb_err"]):
            raise RuntimeError("sequence DMA failed")
    finally:
        engine.active(0)
        if dma is not None:
            dma.close()

def check_int(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid IO parameter")
    return value

def stop_pwm():
    global pwm, pwm_pin
    if pwm is not None:
        pwm.deinit()
        Pin(pwm_pin, Pin.IN, None)
        pwm = pwm_pin = None

def io_command(op, args):
    global pwm, pwm_pin
    if op == "sequence":
        steps = args["steps"]
        if not 1 <= len(steps) <= 1024 or pwm_pin in BANK:
            raise ValueError("invalid sequence or PWM active")
        # From OUT pins to next OUT pins: X+6 ticks at 8 MHz.
        words = array("I", [len(steps)-1])
        duration = 0
        for mask, us in steps:
            duration += check_int(us, 1, 20000)
            words.append(((us*8-6) << 4) | check_int(mask, 0, 15))
        engine = rp2.StateMachine(4, timed_bank, freq=8000000, out_base=Pin(12))
        run_words(engine, words, duration)
        for i in range(4):
            Pin(12+i, Pin.OUT, value=(words[-1] >> i) & 1)
        return True
    pin = check_int(args["pin"], 0, 28)
    if op == "adc" and pin in ANALOG:
        Pin(pin, Pin.IN, None)
        return machine.ADC(Pin(pin)).read_u16()
    if pin not in DIGITAL:
        raise ValueError("reserved pin")
    if op == "pwm_stop":
        if pwm_pin is not None and pin != pwm_pin:
            raise ValueError("different PWM active")
        stop_pwm()
        return True
    if pin == pwm_pin:
        raise ValueError("stop PWM first")
    if op == "gpio_write":
        Pin(pin, Pin.OUT, value=check_int(args["level"], 0, 1))
    elif op == "gpio_read":
        return Pin(pin, Pin.IN, None).value()
    elif op == "gpio_hiz":
        Pin(pin, Pin.IN, None)
    elif op == "pwm_start":
        if pwm is not None:
            raise ValueError("only one PWM")
        hz = check_int(args["hz"], 100, 1000000)
        duty = check_int(args["duty"], 1, 99)
        pwm_pin = pin
        pwm = machine.PWM(Pin(pin), freq=hz, duty_u16=(65535*duty+50)//100)
    elif op == "pulse":
        width = check_int(args["width_us"], 1, 100000)
        engine = rp2.StateMachine(5, one_pulse, freq=2000000, set_base=Pin(pin))
        run_words(engine, [width*2-2])
        Pin(pin, Pin.OUT, value=0)
    else:
        raise ValueError("invalid IO command")
    return True

# SM8: five ticks per state including wrap. GP12..14 are a dedicated bank.
@rp2.asm_pio(out_init=(rp2.PIO.OUT_LOW,)*3, out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def rotating():
    pull(block)
    mov(isr, osr)
    wrap_target()
    label("restart")
    mov(osr, isr)
    out(x, 3)
    label("state")
    out(pins, 3)
    jmp(x_dec, "more")
    jmp("restart")
    label("more")
    jmp("state") [2]
    wrap()

# SM9: one Mode 0 frame. Dedicated bus only, CS17 SCK18 MOSI19 MISO16.
@rp2.asm_pio(out_init=rp2.PIO.IN_LOW, set_init=rp2.PIO.IN_LOW,
             out_shiftdir=rp2.PIO.SHIFT_LEFT, in_shiftdir=rp2.PIO.SHIFT_LEFT)
def spi_target():
    pull(block)
    set(x, 7)
    wait(0, gpio, 17)
    set(pindirs, 1)
    label("bit")
    out(pins, 1)
    wait(1, gpio, 18)
    in_(pins, 1)
    wait(0, gpio, 18)
    jmp(x_dec, "bit")
    set(pindirs, 0)
    wait(1, gpio, 17)
    push(block)

virtual = None
virtual_mode = None

def virtual_stop():
    global virtual, virtual_mode
    if virtual is not None:
        virtual.active(0)
        for n in ((16,17,18,19) if virtual_mode=="spi" else (12,13,14)):
            Pin(n,Pin.IN,None)
    virtual = virtual_mode = None
    return True

def peripheral(args):
    global virtual,virtual_mode
    mode=args["mode"]
    if mode=="stop":
        return virtual_stop()
    if mode=="received":
        if virtual_mode!="spi":
            raise ValueError("arm SPI first")
        return virtual.get() & 255 if virtual.rx_fifo() else None
    if virtual is not None:
        raise ValueError("peripheral busy")
    if mode=="spi":
        if spi is not None or cs is not None:
            raise ValueError("SPI master configured")
        word=check_int(args["reply"],0,255)<<24
        for n in (16,17,18,19):
            Pin(n,Pin.IN,None)
        virtual=rp2.StateMachine(9,spi_target,freq=20000000,
            out_base=Pin(16),set_base=Pin(16),in_base=Pin(19))
    elif mode in ("ab","hall"):
        if pwm_pin in BANK:
            raise ValueError("PWM active")
        states=[0,1,3,2] if mode=="ab" else [1,5,4,6,2,3]
        if args["reverse"]:
            states.reverse()
        word=len(states)-1
        for i,v in enumerate(states):
            word |= v << (3*i+3)
        hz=check_int(args["hz"],1000,100000)
        virtual=rp2.StateMachine(8,rotating,freq=hz*len(states)*5,out_base=Pin(12))
    else:
        raise ValueError("unknown peripheral")
    virtual_mode=mode
    virtual.put(word)
    virtual.active(1)
    return True

def release():
    global uart, spi, cs, target, sm
    virtual_stop()
    stop_pwm()
    if sm is not None:
        sm.active(0)
        sm = None
    for number in DIGITAL + ANALOG:
        Pin(number, Pin.IN, None)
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
    for pin in (0, 1, 4, 5, 8, 16, 17, 18, 19):
        Pin(pin, Pin.IN, None)
    return True

def burst(hz, count):
    global sm
    if not (1000 <= hz <= 20000 and 1 <= count <= 16):
        raise ValueError("burst bounds")
    if sm is not None:
        sm.active(0)
    if pwm_pin in (10, 11):
        raise ValueError("stop PWM on GP10/11 first")
    # T1 and T2 are tied at the DUT during a burst. Release T2 before driving T1.
    feedback = Pin(11, Pin.IN, Pin.PULL_DOWN)
    out_pin = Pin(10, Pin.OUT, value=0)
    sm = rp2.StateMachine(6, pulse_feedback, freq=10*hz,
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

FW_VERSION = "2.1.0"
IDLE_MS = 30000

def handle(op, args):
    if op == "heartbeat":
        return True
    if op == "hello":
        return {"fw": FW_VERSION, "api": 2, "build": "RPI_PICO2", "uid": binascii.hexlify(machine.unique_id()).decode(),
                "virtual": 1, "io": 1, "faults": 1, "target_i2c": hasattr(machine, "I2CTarget")}
    if op=="virtual":
        return peripheral(args)
    if virtual_mode=="spi" and op in ("spi","spi_frame"):
        raise ValueError("SPI target active")
    if virtual_mode in ("ab","hall") and (op=="sequence" or args.get("pin") in BANK):
        raise ValueError("rotating output active")
    if op == "release":
        return release()
    if op in ("gpio_write", "gpio_read", "gpio_hiz", "pulse", "pwm_start", "pwm_stop", "adc", "sequence"):
        return io_command(op, args)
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

def expired(last, now):
    return time.ticks_diff(now, last) >= IDLE_MS

def serve():
    import select
    release()
    poll = select.poll()
    poll.register(sys.stdin, select.POLLIN)
    active = False
    raw = bytearray()
    try:
        while True:
            # Bound partial lines too. Never block on readline after a lost USB host.
            ready = poll.poll(100)
            if active and expired(last, time.ticks_ms()):
                active = False
                raw = bytearray()
                release()
            if not ready:
                continue
            char = sys.stdin.read(1)
            if not char:
                release()
                active = False
                raw = bytearray()
                time.sleep_ms(100)
                continue
            if char != "\n":
                if len(raw) < 16384:
                    raw.extend(char.encode())
                else:
                    raw = bytearray(b"!")
                    release()
                    active = False
                continue
            line_in, raw = raw, bytearray()
            if not line_in or line_in[0] != 64:
                continue
            seq = -1
            try:
                req = json.loads(bytes(line_in[1:]).decode())
                seq = req["seq"]
                if not active and req["op"] not in ("hello", "release"):
                    raise RuntimeError("Session expired; reconnect")
                result = {"seq": seq, "value": handle(req["op"], req["args"])}
                # Count idle time only after the synchronous command has completed.
                last = time.ticks_ms()
                active = active or req["op"] == "hello"
            except Exception as exc:
                release()
                result = {"seq": seq, "error": repr(exc)}
            print("@" + json.dumps(result))
    finally:
        release()

if __name__ == "__main__":
    serve()
