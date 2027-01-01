#include "../dut/agent.h"
#include <assert.h>
#include <string.h>
static uint8_t sample = 0xA5;
static enum bench_i2c_result status = BENCH_OK;
#ifdef ENABLE_FAULT_MONITOR
enum bench_event board_take_uart_event(uint8_t *value)
{
    *value = 0xA7;
    return BENCH_RECEIVED;
}
enum bench_event board_take_spi_event(uint8_t *value)
{
    (void)value;
    return BENCH_SHORT;
}
#endif
static uint32_t edges = UINT32_MAX;
void board_counter_clear(void) { edges = 0; }
uint32_t board_counter_read(void) { return edges; }
enum bench_i2c_result board_read_register(uint8_t addr, uint8_t reg, uint8_t *out)
{
    if (addr == 0x51) { return BENCH_ADDR_NACK; }
    if (addr != 0x50 || reg != 0x10) { return BENCH_IO_ERROR; }
    *out = sample;
    return status;
}
static void check(const char *s, const char *expected)
{
    char out[12];
    size_t n = bench_command((const uint8_t *)s, strlen(s), out);
    assert(n == strlen(expected));
    assert(!strcmp(out, expected));
}
int main(void)
{
    check("VERSION?", "V:unknown\n");
    check("PING\r", "PONG\n");
    check("BAD!", "ERR\n");
    check("COUNT?", "4294967295\n");
    check("CLR", "OK\n");
    check("COUNT?", "0\n");
    check("RD 50 10", "A5\n");
    check("RD 51 10", "NACK\n");
    check("RD 50 11", "IOERR\n");
    check("RD 52 10", "ERR\n");
    check("RD 50 GG", "ERR\n");
#ifdef ENABLE_FAULT_MONITOR
    check("UART?", "OK:A7\n");
    check("SPI?", "SHORT\n");
    check("SAMPLE?", "OK:A5\n");
    sample = 0xFF;
    check("SAMPLE?", "INVALID\n");
    status = BENCH_ADDR_NACK;
    check("SAMPLE?", "NACK\n");
    status = BENCH_IO_ERROR;
    check("SAMPLE?", "IOERR\n");
#else
    check("UART?", "ERR\n");
#endif
    return 0;
}
