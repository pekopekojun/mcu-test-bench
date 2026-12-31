"""Optional timing model. Run directly with rp2040-pio-emulator installed."""

from collections import deque

from pioemu import State, emulate


def edges(program, words):
    pending = deque(words)
    state = State(
        transmit_fifo=deque(pending.popleft() for _ in range(min(4, len(words)))),
        pin_directions=15,
    )
    events = []
    for before, after in emulate(
        program,
        initial_state=state,
        set_count=1,
        out_count=4,
        wrap_top=len(program) - 1,
        stop_when=lambda op, s: bool(s.receive_fifo) or s.clock > 10000,
    ):
        # Model paced DMA refill, at most four words in the TX FIFO.
        if pending and len(after.transmit_fifo) < 4:
            after.transmit_fifo.append(pending.popleft())
        if before.pin_values != after.pin_values:
            events.append((before.clock, after.pin_values))
    assert len(after.receive_fifo) == 1
    return events


if __name__ == "__main__":
    # Hand-encoded equivalents of one_pulse and timed_bank in pico/main.py.
    for us in (1, 2, 10, 1000):
        events = edges([0x80A0, 0xA027, 0xE001, 0x0043, 0xE000, 0x8020], [us * 2 - 2])
        assert events == [(2, 1), (2 + us * 2, 0)], events
    words = [
        ((us * 8 - 6) << 4) | mask for mask, us in [(2, 1), (3, 10), (2, 5), (0, 1)]
    ]
    events = edges(
        [0x80A0, 0xA047, 0x80A0, 0x6004, 0x603C, 0x0045, 0x0182, 0x8020], [3] + words
    )
    assert events == [(3, 2), (11, 3), (91, 2), (131, 0)], events
    events = edges(
        [0x80A0, 0xA047, 0x80A0, 0x6004, 0x603C, 0x0045, 0x0182, 0x8020],
        [1023] + [32 | (1 - i % 2) for i in range(1024)],
    )
    assert events == [(3 + 8 * i, 1 - i % 2) for i in range(1024)]
    print("PIO pulse and bank timings passed")
