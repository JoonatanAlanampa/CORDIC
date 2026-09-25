# CORDIC-1 on a real ULX3S — bit-exact against RTL simulation

**Run 2026-09-25 on a ULX3S 85F (v3.0.8, LFE5U-85F, IDCODE 0x41113043),
25 MHz on-board clock. Result: 389 of 389 hardware signatures identical to
RTL simulation, bit for bit.**

## Method

`tt_um_joonatanalanampa_cordic` is instantiated **unchanged** — the RTL at the
submitted revision (`src/` is identical between `b646d05` and this commit).
`meter_core.sv` sits around it:

1. drive frequency code *c*, hold the DUT in reset for 16 clocks, release;
2. for exactly 2^*n* clocks, fold **every `uo_out` byte of every clock** into
   a CRC-32 and count sine-stream ones, square/heartbeat edges and where they
   land;
3. send the result to the PC over the FTDI UART (`ulx3s_meter.sv`, 115200 8N1).

The same `meter_core` + DUT run in iverilog (`tb_meter.sv`). A single wrong
bit on any output pin in any clock changes the CRC. The CRC itself was checked
against zlib over a dumped simulation stream (code 0, 2^16 clocks: `21994a53`
both ways), and `check.py` was shown to fail a log with one CRC altered.

| Log (`hw-2026-09-25/`) | Codes              |      Clocks per code | Passes on board | Bit-exact |
|------------------------|--------------------|---------------------:|----------------:|----------:|
| `n16.txt`              | all 128            |     65,536  (2.6 ms) |               1 |   128/128 |
| `n20.txt`              | all 128            |  1,048,576   (42 ms) |               3 |   128/128 |
| `n24.txt`              | 0, 1, 64, 126, 127 | 16,777,216  (0.67 s) |               1 |       5/5 |

The three `n20` passes on the board were identical to each other. CI (`fpga`
workflow) rebuilds both bitstreams with 25 MHz timing enforced and
re-simulates `n16.txt` on every push.

## What the counters say (from `n24.txt`, 25 MHz clock)

| Code | Square period (clocks) | Measured (Hz) | Model inc/2^20 x 25e6/360 (Hz) |
|-----:|-----------------------:|--------------:|-------------------------------:|
|    0 |               56978.29 |       438.764 |                        438.756 |
|    1 |              368640.00 |        67.817 |                         67.817 |
|   64 |                5760.00 |      4340.278 |                       4340.278 |
|  126 |                2925.71 |      8544.922 |                       8544.922 |
|  127 | first rise @ 6,291,361 |         1.987 |                          1.987 |

Heartbeat `uo[0]`: first rise at exactly 2^23 clocks (1.49 Hz). Sine stream
`uo[7]` density 0.500 at every audio code (zero-mean sine, offset binary).

**Finding:** the DDS sample period is **360** clocks, not 359. The engine's
operation is the formally proven 359 cycles; `project.sv` spends one more
clock re-issuing it (`eng_busy` clears on `done`, the next `start` follows a
clock later). So at 25 MHz the sample rate is 69.44 kHz and the wake-up
tone is **438.76 Hz**, not 440.0 Hz (-4.9 cents). Simulation shows the same —
it is the RTL, not the FPGA. `bringup/cordic1_bringup.py` models 359 but
checks within 8%, so it will not false-fail on the silicon.

## Reproduce (Linux)

```sh
# bitstream (same commands as .github/workflows/fpga.yaml)
yosys -q -p "read_verilog -sv src/project.sv src/cordic.sv fpga/meter/meter_core.sv fpga/meter/ulx3s_meter.sv; synth_ecp5 -top ulx3s_meter -json meter.json"
nextpnr-ecp5 --85k --package CABGA381 --json meter.json --lpf fpga/meter/ulx3s_meter.lpf --textcfg meter.config
ecppack meter.config meter.bit
fujprog meter.bit                    # or: openFPGALoader -b ulx3s meter.bit  (SRAM only)

python3 fpga/meter/meter_host.py 20 0-127 > n20.txt    # /dev/ttyUSB0
python3 fpga/meter/check.py n20.txt                    # re-simulates, exit 0 = bit-exact
```

Loading to SRAM leaves the board's SPI flash untouched; a power cycle
restores whatever boots from it.
