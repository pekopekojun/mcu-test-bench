#include "../dut/agent.h"
#include <assert.h>
#include <string.h>
static uint32_t edges = UINT32_MAX;
void board_counter_clear(void) { edges = 0; }
uint32_t board_counter_read(void) { return edges; }
enum bench_i2c_result board_read_register(uint8_t addr, uint8_t reg, uint8_t *out)
{
    if (addr == 0x51) { return BENCH_ADDR_NACK; }
    if (addr != 0x50 || reg != 0x10) { return BENCH_IO_ERROR; }
    *out = 0xA5;
    return BENCH_OK;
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
    return 0;
}
