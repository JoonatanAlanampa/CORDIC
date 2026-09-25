# SPDX-FileCopyrightText: © 2026 Joonatan Alanampa
# SPDX-License-Identifier: Apache-2.0
"""
Host-side test for cordic1_bringup.py — run on CPython, no hardware.

The chips land ~mid-2027, so the bring-up script would otherwise sit untested
for a year. This stubs `machine`, `time` and `ttboard.demoboard` with a virtual
demo board whose pins follow the CORDIC-1 pin model from src/project.sv, then
runs the real script against it:

  * a GOOD die must pass every check;
  * four broken setups (dead DDS, stuck level bar, rail-parked sigma-delta,
    and a DIP switch vetoing an input pin) must each be caught — a bring-up
    script that cannot fail is worthless.

    python bringup/test_bringup_host.py

If TT_FIRMWARE_SRC points at a checkout of tt-micropython-firmware's
microcotb submodule (`.../microcotb/src`), the virtual board wires up the
REAL microcotb IO port class instead of a stand-in, so the script's
read/write idioms are exercised against shipping firmware code rather than
against my idea of it. CI does this at a pinned commit; without the variable
the test still runs, just against the stand-in.
"""

import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Import the real firmware port class FIRST, while `time` is still CPython's:
# microcotb does `from time import monotonic`, which the stubbed time module
# installed below cannot provide. A set-but-unusable TT_FIRMWARE_SRC is a hard
# error — a green run that quietly fell back to the stand-in would claim
# firmware coverage it does not have.
FW_SRC = os.environ.get("TT_FIRMWARE_SRC")
REAL_IO = None
if FW_SRC:
    sys.path.insert(0, FW_SRC)
    from microcotb.ports.io import IO as REAL_IO  # noqa: N811

CLK_HZ = 25_000_000
OPS_DIV = 360
POLL_US = 40.0  # cost of one output-byte read, i.e. the polling sample rate


# ------------------------------------------------------------ virtual clock
class VClock:
    def __init__(self):
        self.us = 0.0

    def advance(self, us):
        self.us += us


CLOCK = VClock()


def _dds_inc(code):
    if code == 0:
        return 6625
    if code == 127:
        return 30
    return code << 10


# ------------------------------------------------------------- die behaviour
class Die:
    """Pin-level model of tt_um_joonatanalanampa_cordic."""

    def __init__(self, fault=None):
        self.clk = CLK_HZ
        self.code = 0
        self.t_reset = 0.0
        self.fault = fault
        self._lcg = 12345
        self.fmax = None  # set by the sweep_fmax test: clock the die stops at
        # a DIP switch physically holding ui_in[3] high: the firmware then
        # refuses to drive that pin, so writes to it silently do not take
        self.dip_mask = 0x08 if fault == "dip_stuck" else 0x00

    def write_ui(self, v):
        self.code = ((v & 0x7F) & ~self.dip_mask) | self.dip_mask

    def read_ui(self):
        return self.code

    # --- derived frequencies ------------------------------------------
    @property
    def f_beat(self):
        return self.clk / (1 << 24)

    @property
    def f_out(self):
        if self.fault == "dead_dds":
            return 1.0  # DDS stuck near DC whatever the code says
        f = _dds_inc(self.code) / (1 << 20) * (self.clk / OPS_DIV)
        if self.fmax is not None and self.clk > self.fmax:
            return f * 0.5  # past its Fmax the die stops tracking
        return f

    # --- pin values at the current virtual time -------------------------
    def _t(self):
        return (CLOCK.us - self.t_reset) / 1e6

    def square(self, f, t=None):
        t = self._t() if t is None else t
        return 1 if (f * t) % 1.0 < 0.5 else 0

    def sine(self):
        return math.sin(2 * math.pi * self.f_out * self._t())

    def byte(self):
        s = self.sine()
        if self.fault == "stuck_bar":
            level = 0
        else:
            level = int((s + 1.0) / 2.0 * 31.0) & 0x1F
        if self.fault == "stuck_sd":
            sd = 1
        else:
            self._lcg = (self._lcg * 1103515245 + 12345) & 0x7FFFFFFF
            sd = 1 if (self._lcg / 0x7FFFFFFF) < (s + 1.0) / 2.0 else 0
        return (
            (sd << 7)
            | (self.square(self.f_out) << 6)
            | (level << 1)
            | self.square(self.f_beat)
        )

    def bit_freq(self, bit):
        """Frequency of a bit that is a clean square (used by time_pulse_us)."""
        if bit == 0:
            return self.f_beat
        if bit == 6:
            return self.f_out
        raise AssertionError("time_pulse_us used on a non-square bit %d" % bit)


DIE = Die()


# ------------------------------------------------------------- fake `machine`
class FakePin:
    def __init__(self, bit):
        self.bit = bit

    def value(self):
        CLOCK.advance(POLL_US)
        return (DIE.byte() >> self.bit) & 1


def fake_time_pulse_us(pin, level, timeout_us=1_000_000):
    """Analytic pulse timer: advance virtual time to the next `level` pulse."""
    f = DIE.bit_freq(pin.bit)
    half_us = 1e6 / (2.0 * f)
    if 2 * half_us > timeout_us:
        CLOCK.advance(timeout_us)
        return -2  # MicroPython's timeout return
    t = (CLOCK.us - DIE.t_reset) / 1e6
    frac = (f * t) % 1.0
    # time until the start of the next pulse at the requested level
    target = 0.0 if level else 0.5
    delta = (target - frac) % 1.0
    CLOCK.advance(delta / f * 1e6)  # skip to the pulse start
    CLOCK.advance(half_us)  # ... and through the pulse
    return int(round(half_us))  # 1 us quantisation, as on real hardware


machine = types.ModuleType("machine")
machine.Pin = FakePin
machine.time_pulse_us = fake_time_pulse_us
sys.modules["machine"] = machine


# ---------------------------------------------------------------- fake `time`
faketime = types.ModuleType("time")
faketime.sleep_ms = lambda ms: CLOCK.advance(ms * 1000.0)
faketime.ticks_us = lambda: int(CLOCK.us)
faketime.ticks_diff = lambda a, b: a - b
sys.modules["time"] = faketime


# ------------------------------------------------------- fake ttboard package
# Ports: the real microcotb IO class (imported at the top of this file) if
# TT_FIRMWARE_SRC was given, else a stand-in with the same surface
# (int(port), port.value, port.value = x).


class FakeByteReg:
    """Stand-in for a microcotb IO port (used when the real one is absent)."""

    def __init__(self, setter=None, getter=None):
        self._set, self._get = setter, getter

    def __int__(self):
        return self._get()

    @property
    def value(self):
        return self._get()

    @value.setter
    def value(self, v):
        self._set(v)


def make_port(name, getter, setter=None):
    if REAL_IO is not None:
        return REAL_IO(name, 8, getter, setter)
    return FakeByteReg(setter=setter, getter=getter)


class FakeStandardPin:
    """tt.pins.uo_outN — the firmware's StandardPin wraps a machine.Pin."""

    def __init__(self, bit):
        self.raw_pin = FakePin(bit)


class FakePins:
    def __init__(self):
        for i in range(8):
            setattr(self, "uo_out%d" % i, FakeStandardPin(i))


class FakeProject:
    def __init__(self, name):
        self.name = name
        self.enabled = False

    def enable(self):
        self.enabled = True


class FakeShuttle:
    def __init__(self):
        setattr(self, "tt_um_joonatanalanampa_cordic",
                FakeProject("tt_um_joonatanalanampa_cordic"))


class FakeDemoBoard:
    def __init__(self):
        self.shuttle = FakeShuttle()
        self.mode = None
        self.pins = FakePins()
        self.ui_in = make_port("ui_in", lambda: DIE.read_ui(), self._set_ui)
        self.uo_out = make_port("uo_out", self._get_uo)

    def _set_ui(self, v):
        DIE.write_ui(int(v))

    def _get_uo(self):
        CLOCK.advance(POLL_US)
        return DIE.byte()

    def clock_project_PWM(self, hz):
        DIE.clk = hz

    def clock_project_stop(self):
        pass

    def reset_project(self, asserted):
        if not asserted:
            DIE.t_reset = CLOCK.us

    @classmethod
    def get(cls):
        return cls()


class PinlessDemoBoard(FakeDemoBoard):
    """A firmware where tt.pins is gone — the fallback path in Board.uo_pin.

    Most likely future breakage, and the branch nothing else exercises: with
    no raw Pin there is no pulse timer, so the script has to fall back to
    polling the output byte and admit which codes it cannot resolve.
    """

    def __init__(self):
        super().__init__()
        del self.pins


ttboard = types.ModuleType("ttboard")
demoboard = types.ModuleType("ttboard.demoboard")
demoboard.DemoBoard = FakeDemoBoard
mode_mod = types.ModuleType("ttboard.mode")


class RPMode:
    ASIC_RP_CONTROL = "ASIC_RP_CONTROL"


mode_mod.RPMode = RPMode
ttboard.demoboard = demoboard
ttboard.mode = mode_mod
sys.modules["ttboard"] = ttboard
sys.modules["ttboard.demoboard"] = demoboard
sys.modules["ttboard.mode"] = mode_mod


# --------------------------------------------------------------------- tests
import cordic1_bringup as bu  # noqa: E402  (must follow the stubs)


def setup(fault=None, board_cls=FakeDemoBoard):
    global DIE
    DIE = Die(fault)
    CLOCK.us = 0.0
    demoboard.DemoBoard = board_cls


def run(fault=None, board_cls=FakeDemoBoard):
    setup(fault, board_cls)
    ok = bu.main()
    failed = [n for n, passed, _ in bu._results if not passed]
    skipped = [n.strip() for n, _ in bu._skipped]
    return ok, failed, skipped


def main():
    print("ports: %s" % ("REAL microcotb IO from %s" % FW_SRC if REAL_IO
                         else "stand-in (set TT_FIRMWARE_SRC for the real one)"))
    print("=" * 70)
    print("GOOD DIE")
    print("=" * 70)
    ok, failed, skipped = run()
    assert ok, "good die must pass every check, but these failed: %s" % failed
    assert not skipped, "nothing should be skipped with pins present: %s" % skipped

    for fault, must_catch in (
        ("dead_dds", "code"),
        ("stuck_bar", "level bar moves"),
        ("stuck_sd", "sigma-delta density"),
        ("dip_stuck", "ui_in drive"),
    ):
        print("\n" + "=" * 70)
        print("FAULT INJECTED: %s" % fault)
        print("=" * 70)
        ok, failed, _ = run(fault)
        assert not ok, "%s die was reported healthy" % fault
        assert any(must_catch in f for f in failed), (
            "%s die failed the wrong checks: %s" % (fault, failed))
        print("-> correctly caught by: %s" % ", ".join(failed))

    print("\n" + "=" * 70)
    print("FIRMWARE WITHOUT tt.pins (polling fallback)")
    print("=" * 70)
    ok, failed, skipped = run(board_cls=PinlessDemoBoard)
    assert ok, "polling fallback must not report failures: %s" % failed
    # the high codes are beyond what byte-polling can resolve: they must be
    # SKIPPED and said so, never quietly passed on an aliased reading
    assert skipped, "no raw Pin, yet nothing was skipped — aliased passes?"
    for code in (96, 126):
        assert any("code %d" % code in s for s in skipped), (
            "code %d should be unresolvable by polling, got skips: %s"
            % (code, skipped))
    assert any("code 0" in n for n, _, _ in bu._results), \
        "The 438.76 Hz wake-up tone is resolvable by polling and should still have been checked"
    print("-> %d codes measured, %d honestly skipped" % (len(bu._results),
                                                         len(skipped)))

    print("\n" + "=" * 70)
    print("demo_scale() — never exercised by main()")
    print("=" * 70)
    setup()
    bu.demo_scale(note_ms=50)
    assert DIE.code == 127, "demo_scale should leave the die in breathe mode"
    print("-> ran, ended in breathe mode")

    print("\n" + "=" * 70)
    print("sweep_fmax() — never exercised by main()")
    print("=" * 70)
    setup()
    DIE.fmax = 42_000_000  # this virtual die stops tracking above 42 MHz
    last = bu.sweep_fmax(start_hz=25_000_000, stop_hz=60_000_000,
                         step_hz=5_000_000)
    assert last is not None, "sweep found no working clock at all"
    assert 40e6 <= last <= 45e6, (
        "sweep_fmax reported %.1f MHz for a die that breaks at 42 MHz" % (last / 1e6))
    print("-> found %.1f MHz for a die that breaks at 42.0 MHz" % (last / 1e6))

    print("\nALL HOST TESTS PASSED")


if __name__ == "__main__":
    main()
