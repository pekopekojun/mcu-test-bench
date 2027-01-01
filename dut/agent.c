#include "agent.h"
#ifdef ENABLE_BENCH_AGENT
#include <string.h>
#ifndef BENCH_FW_ID
#define BENCH_FW_ID "unknown"
#endif
/* V: + at most eight identifier bytes + LF + NUL. */
typedef char check_fw_id_size[(sizeof(BENCH_FW_ID) <= 9 && sizeof(BENCH_FW_ID) > 1) ? 1 : -1];
static const char hex[] = "0123456789ABCDEF";

static size_t reply(char *out, const char *s)
{
    size_t n = 0;
    while (*s != '\0') { out[n++] = *s++; }
    out[n++] = '\n';
    out[n] = '\0';
    return n;
}

static int digit(uint8_t c)
{
    if (c >= '0' && c <= '9') { return c - '0'; }
    if (c >= 'A' && c <= 'F') { return c - 'A' + 10; }
    return -1;
}

static size_t decimal(char *out, uint32_t val)
{
    char digits[10];
    size_t n = 0;
    do {
        digits[n++] = (char)('0' + (val % 10U));
        val /= 10U;
    } while (val != 0U);
    for (size_t i = 0; i < n; i++) { out[i] = digits[n - 1U - i]; }
    out[n++] = '\n';
    out[n] = '\0';
    return n;
}

#ifdef ENABLE_FAULT_MONITOR
static size_t diagnostic(char *out, enum bench_event event, uint8_t value)
{
    switch (event) {
    case BENCH_RECEIVED:
        reply(out, "OK:00");
        out[3] = hex[value >> 4];
        out[4] = hex[value & 15U];
        return 6;
    case BENCH_PARITY: return reply(out, "PARITY");
    case BENCH_FRAMING: return reply(out, "FRAMING");
    case BENCH_SHORT: return reply(out, "SHORT");
    case BENCH_LONG: return reply(out, "LONG");
    case BENCH_BAD_DATA: return reply(out, "BAD_DATA");
    case BENCH_NONE: return reply(out, "NONE");
    default: return reply(out, "IOERR");
    }
}
#endif

size_t bench_command(const uint8_t *p, size_t n, char out[12])
{
    if (!out) { return 0; }
    if (!p || n > 65U) { return reply(out, "ERR"); }
    if (n && p[n - 1U] == '\r') { --n; }
    if (n == 8U && !memcmp(p, "VERSION?", 8)) { return reply(out, "V:" BENCH_FW_ID); }
    if (n == 4U && !memcmp(p, "PING", 4)) { return reply(out, "PONG"); }
#ifdef ENABLE_FAULT_MONITOR
    if (n == 5U && !memcmp(p, "UART?", 5)) {
        uint8_t value = 0;
        enum bench_event event = board_take_uart_event(&value);
        return diagnostic(out, event, value);
    }
    if (n == 4U && !memcmp(p, "SPI?", 4)) {
        uint8_t value = 0;
        enum bench_event event = board_take_spi_event(&value);
        return diagnostic(out, event, value);
    }
    if (n == 7U && !memcmp(p, "SAMPLE?", 7)) {
        uint8_t value = 0;
        enum bench_i2c_result status = board_read_register(0x50, 0x10, &value);
        if (status == BENCH_ADDR_NACK) { return reply(out, "NACK"); }
        if (status != BENCH_OK) { return reply(out, "IOERR"); }
        if (value == 0xFFU) { return reply(out, "INVALID"); }
        return diagnostic(out, BENCH_RECEIVED, value);
    }
#endif
    if (n == 3U && !memcmp(p, "CLR", 3)) {
        board_counter_clear();
        return reply(out, "OK");
    }
    if (n == 6U && !memcmp(p, "COUNT?", 6)) {
        return decimal(out, board_counter_read());
    }
    if (n == 8U && !memcmp(p, "RD 5", 4) && (p[4] == '0' || p[4] == '1') && p[5] == ' ') {
        int high = digit(p[6]), low = digit(p[7]);
        if (high < 0 || low < 0) { return reply(out, "ERR"); }
        uint8_t reg = (uint8_t)(16 * high + low);
        uint8_t val = 0;
        enum bench_i2c_result status = board_read_register(
            (uint8_t)(0x50 + (p[4] - '0')), reg, &val);
        if (status == BENCH_ADDR_NACK) { return reply(out, "NACK"); }
        if (status != BENCH_OK) { return reply(out, "IOERR"); }
        out[0] = hex[val >> 4];
        out[1] = hex[val & 15U];
        out[2] = '\n';
        out[3] = '\0';
        return 3;
    }
    return reply(out, "ERR");
}
#endif
