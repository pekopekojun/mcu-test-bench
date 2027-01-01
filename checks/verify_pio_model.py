from collections import deque
from pioemu import emulate, State

# Hand-encoded equivalent. In/out base 0 for ideal loopback.
prog = [0x80A0, 0xA027, 0xA0C3, 0xE201, 0x4101, 0xE200, 0x4001, 0x0043, 0x8020]
for n in range(1, 17):
    init = State(transmit_fifo=deque([n - 1]), pin_directions=1)
    edges = []
    for pre, post in emulate(
        prog,
        initial_state=init,
        stop_when=lambda op, s: bool(s.receive_fifo) or s.clock >= 200,
        shift_isr_right=False,
        set_count=1,
        wrap_top=8,
    ):
        if pre.pin_values != post.pin_values:
            edges.append((pre.clock, post.pin_values))
    assert edges == [(3 + 5 * i, 1 - i % 2) for i in range(2 * n)], edges
    assert post.receive_fifo[0] == int("10" * n, 2), post
    print(n, post.clock, hex(post.receive_fifo[0]))
