#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Drive ulx3s_meter over the FTDI UART and print SIG lines in the tb_meter format.

usage: meter_host.py <log2n> <code> [<code> ...]     (code range a-b allowed)
"""
import os, select, struct, sys, termios, time

DEV = "/dev/ttyUSB0"


def open_port():
    fd = os.open(DEV, os.O_RDWR | os.O_NOCTTY)
    a = termios.tcgetattr(fd)
    a[0] = 0                                   # iflag: raw
    a[1] = 0                                   # oflag
    a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    a[3] = 0                                   # lflag: raw
    a[4] = a[5] = termios.B115200
    a[6][termios.VMIN] = 0
    a[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, a)
    termios.tcflush(fd, termios.TCIOFLUSH)
    return fd


def read_exact(fd, n, timeout):
    buf = b""
    end = time.monotonic() + timeout
    while len(buf) < n:
        left = end - time.monotonic()
        if left <= 0:
            raise TimeoutError(f"got {len(buf)}/{n} bytes: {buf.hex()}")
        r, _, _ = select.select([fd], [], [], left)
        if r:
            buf += os.read(fd, n - len(buf))
    return buf


def measure(fd, code, log2n):
    termios.tcflush(fd, termios.TCIFLUSH)
    os.write(fd, bytes([code & 0x7F, 0x80 | log2n]))
    f = read_exact(fd, 32, (1 << log2n) / 25e6 + 2.0)
    if f[:2] != b"\xa5\x5a" or f[2] != code or f[3] != log2n:
        raise ValueError(f"bad frame header: {f[:4].hex()} for code {code} n {log2n}")
    return struct.unpack("<7I", f[4:])


def main():
    log2n = int(sys.argv[1])
    codes = []
    for a in sys.argv[2:]:
        if "-" in a:
            lo, hi = map(int, a.split("-"))
            codes += range(lo, hi + 1)
        else:
            codes.append(int(a))
    fd = open_port()
    for c in codes:
        crc, ones7, rise6, first6, last6, rise0, first0 = measure(fd, c, log2n)
        print(f"SIG {c} {log2n} {crc:08x} {ones7} {rise6} {first6} {last6} {rise0} {first0}",
              flush=True)
    os.close(fd)


if __name__ == "__main__":
    main()
