#ifndef BENCH_AGENT_H
#define BENCH_AGENT_H
#include <stdint.h>
#include <stddef.h>
#ifdef ENABLE_BENCH_AGENT
/* Test image only. Pass the bytes before LF, with optional trailing CR.
 * Output buffer must hold at least 12 bytes. Send exactly the returned length.
 * Invoke in thread/main-loop context. One request at a time. */
size_t bench_command(const uint8_t *data, size_t len, char out[12]);
/* Implement these using the DUT drivers. No target registers assumed. */
void board_counter_clear(void);
uint32_t board_counter_read(void);
enum bench_i2c_result { BENCH_OK, BENCH_ADDR_NACK, BENCH_IO_ERROR };
/* 7-bit unshifted address, 8-bit register and 1-byte result. Bound the wait. */
enum bench_i2c_result board_read_register(uint8_t addr, uint8_t reg, uint8_t *value);
#ifdef ENABLE_FAULT_MONITOR
/* Atomically consume the DUT driver's result, including rejected frames.
 * For BENCH_RECEIVED write the accepted payload byte to value. */
enum bench_event { BENCH_NONE, BENCH_RECEIVED, BENCH_PARITY, BENCH_FRAMING,
                   BENCH_SHORT, BENCH_LONG, BENCH_BAD_DATA, BENCH_OTHER };
enum bench_event board_take_uart_event(uint8_t *value);
enum bench_event board_take_spi_event(uint8_t *value);
#endif
#endif
#endif
