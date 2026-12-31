"""Optional timing model. Run directly with rp2040-pio-emulator installed."""

from collections import deque

from pioemu import State, emulate


def edges(program, words):
    state = State(transmit_fifo=deque(words), pin_directions=15)
    events = []
    for before, after in emulate(
        program,
        initial_state=state,
        set_count=1,
        out_count=4,
        wrap_top=len(program) - 1,
        stop_when=lambda op, s: len(s.receive_fifo) == len(words) or s.clock > 10000,
    ):
        if before.pin_values != after.pin_values:
            events.append((before.clock, after.pin_values))
    assert len(after.receive_fifo) == len(words)
    return events


if __name__ == "__main__":
    # Hand-encoded equivalents of one_pulse and timed_bank in pico/main.py.
    for us in (1, 2, 10, 1000):
        events = edges([0x80A0, 0xA027, 0xE001, 0x0043, 0xE000, 0x8020], [us * 2 - 2])
        assert events == [(2, 1), (2 + us * 2, 0)], events
    words = [
        ((us * 8 - 6) << 4) | mask for mask, us in [(2, 1), (3, 10), (2, 5), (0, 1)]
    ]
    events = edges([0x80A0, 0x6004, 0x603C, 0x0043, 0xA0C3, 0x8020], words)
    assert events == [(1, 2), (9, 3), (89, 2), (129, 0)], events
    print("PIO pulse and bank timings passed")
