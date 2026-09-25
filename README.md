![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# CORDIC-1 — a one-tile sine generator that wakes up singing

Standalone sine-generator instrument chip for TinyTapeout Sky130: a
bit-serial CORDIC engine (verified exhaustively — all 65,536 angles, worst
error 5 LSB) swept by a DDS, streaming sigma-delta sine on the Audio Pmod
pin. Powers up playing concert A — 438.76 Hz measured at the 25 MHz clock
(4.9 cents flat of 440); 127 switch-selectable frequencies (67.8 Hz–8.54 kHz
measured, FFT-verified -65 dBc harmonics), a 1.99 Hz LED breathe mode, a phase-locked square sync,
and a heartbeat pilot light. 921 cells, one tile, no bus, no host, no
software.

- **[Interactive die viewer (2D/3D)](https://joaln27.github.io/CORDIC/)** — pan around the actual GDS layout
- [Datasheet](docs/info.md) — pinout, frequency table, bring-up
- [Formal proof](formal/) — SymbiYosys k-induction over the engine's
  control path (never hangs, exact schedule, single done per op), on top
  of the exhaustive 65,536-angle simulation
- **Prebuilt ULX3S bitstream**: [`fpga/build/cordic_ulx3s.bit`](fpga/build/cordic_ulx3s.bit) — flash and listen, no toolchain needed
- [Silicon bring-up](bringup/) — MicroPython self-check for the TT demo
  board RP2040, waiting for the chips (~mid-2027); it is tested today
  against a virtual die, including dice it must reject
- **[Verified on a real ULX3S 85F](fpga/meter/)** (2026-09-25) — every
  output bit of every clock, all 128 frequency codes, identical to RTL
  simulation (389/389 CRC-32 signatures, bit-exact)
- [FPGA harness](fpga/) — verify the exact ASIC RTL on a ULX3S 85F
  (`powershell -File fpga\synth.ps1`, then `openFPGALoader -b ulx3s fpga\build\cordic_ulx3s.bit`)

## PPA (from signoff, SkyWater 130 nm, nominal tt/25C/1.80V)

| | |
|---|---|
| **Power** | ~0.56 mW at the 25 MHz ship clock (OpenSTA estimate at 50 MHz: 1.12 mW, 47% clock tree; leakage 7.8 nW — 0.0007%). A coin cell could hum concert A for ~50 days. |
| **Performance** | Ships at 25 MHz; signoff-clean at 50 MHz across all corners (incl. ss/100C/1.60V); nominal Fmax ~115 MHz. 69.44k sine samples/s: one every 360 clocks, measured on the ULX3S — the formally proven constant 359-cycle engine operation plus one re-issue clock (data-independent timing: no sample jitter). |
| **Area** | 1 tile = 167x108 um ~ 0.018 mm^2; 921 standard cells (~240 flops), 74.0% utilization. |

The bit-serial trade in one line: ~20x less throughput than the parallel
engine (irrelevant — the 69.4 kHz DDS is fully fed) for 2.6x less area
(194% -> 74% of a tile) and 4.6x clock margin from 1-bit-adder paths.

## Verification

Five independent layers (see [test/README.md](test/README.md)):

1. **Exhaustive simulation** — all 65,536 input angles vs reference math
2. **Formal proof** — SymbiYosys k-induction over the control path
3. **Spectral test** — FFT of the output stream, worst harmonic −65 dBc
4. **Gate-level simulation** — the same tests re-run in CI against the
   placed-and-routed netlist
5. **FPGA hardware** — the unchanged RTL on a real ULX3S 85F: a CRC-32 over
   every `uo_out` byte for 2^20 clocks after reset, all 128 codes, matches
   simulation bit for bit ([fpga/meter/](fpga/meter/)); CI re-checks the
   hardware log on every push

Built with the fully open-source flow: Yosys + OpenROAD (LibreLane),
Icarus/cocotb, SymbiYosys, nextpnr — on the
[TinyTapeout](https://tinytapeout.com) SkyWater 130 nm shuttle
infrastructure.

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that aims to make it easier and cheaper than ever to get your digital and analog designs manufactured on a real chip.

To learn more and get started, visit https://tinytapeout.com.

## Resources

- [FAQ](https://tinytapeout.com/faq/)
- [Digital design lessons](https://tinytapeout.com/digital_design/)
- [Learn how semiconductors work](https://tinytapeout.com/siliwiz/)
- [Join the community](https://tinytapeout.com/discord)
- [Build your design locally](https://www.tinytapeout.com/guides/local-hardening/)

## What next?

- [Submit your design to the next shuttle](https://app.tinytapeout.com/).
- Edit [this README](README.md) and explain your design, how it works, and how to test it.
- Share your project on your social network of choice:
  - LinkedIn [#tinytapeout](https://www.linkedin.com/search/results/content/?keywords=%23tinytapeout) [@TinyTapeout](https://www.linkedin.com/company/100708654/)
  - Mastodon [#tinytapeout](https://chaos.social/tags/tinytapeout) [@matthewvenn](https://chaos.social/@matthewvenn)
  - X (formerly Twitter) [#tinytapeout](https://twitter.com/hashtag/tinytapeout) [@tinytapeout](https://twitter.com/tinytapeout)
  - Bluesky [@tinytapeout.com](https://bsky.app/profile/tinytapeout.com)
