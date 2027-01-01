"""Shared PC-side protocol limits. Firmware validates independently."""

MAX_UART_CHARS = 64
MAX_SPI_BYTES = 64


def valid_uart(text):
    return (
        isinstance(text, str)
        and 1 <= len(text) <= MAX_UART_CHARS
        and text.isascii()
        and text.isprintable()
    )


def valid_spi(data):
    return (
        isinstance(data, (bytes, bytearray, memoryview))
        and 1 <= memoryview(data).nbytes <= MAX_SPI_BYTES
    )
