"""Offline reference for a server monitor and a PLC supervisory lease.

No network, physical outputs, or safety logic. Times supplied by tests are
deterministic; a real receiver passes its own monotonic clock for elapsed time.
"""

import argparse
from dataclasses import dataclass
from math import isfinite
from time import monotonic
import unittest

U32 = 1 << 32


@dataclass(frozen=True)
class Beat:
    epoch: str
    seq: int
    source_utc: float
    cycle_ok: bool = True


class Monitor:
    """One authorised source; call from one task or protect with a lock."""

    def __init__(self, epoch, *, soft=3.5, hard=6.5, max_age=2.0,
                 future_skew=0.25, recovery=3, recovery_spacing=0.75,
                 clock=monotonic):
        if not (epoch and 0 < soft < hard and max_age > 0
                and future_skew >= 0 and type(recovery) is int and recovery > 0
                and 0 < recovery_spacing < soft
                and all(map(isfinite, (soft, hard, max_age, future_skew,
                                       recovery_spacing)))):
            raise ValueError("invalid monitor settings")
        self.epoch = epoch
        self.soft, self.hard = soft, hard
        self.max_age, self.future_skew = max_age, future_skew
        self.recovery, self.clock = recovery, clock
        self.recovery_spacing = recovery_spacing
        self.last_seq = self.last_rx = None
        self.good_run = 0
        self.last_recovery_sample = None
        self.cycle_ok = False
        self.armed = False

    def accept(self, beat, *, now_utc):
        """Adapter must authenticate and decode before calling this method."""
        now = self.clock()
        if beat.epoch != self.epoch:
            return "wrong_epoch"
        if type(beat.seq) is not int or not 0 <= beat.seq < U32:
            return "invalid_seq"
        if type(beat.cycle_ok) is not bool:
            return "invalid_health"
        age = now_utc - beat.source_utc
        if not isfinite(age) or not -self.future_skew <= age <= self.max_age:
            return "outside_freshness_window"

        step = None if self.last_seq is None else (beat.seq - self.last_seq) % U32
        if step == 0:
            return "duplicate"
        if step is not None and step >= U32 // 2:
            return "old_or_ambiguous"
        # Expiry must be checked on arrival too, even if no tick ran meantime.
        gap = self.last_rx is None or now - self.last_rx >= self.soft
        if gap or not beat.cycle_ok or step != 1:
            self.armed = False
        if gap or step != 1 or not beat.cycle_ok:
            self.good_run = 0
            self.last_recovery_sample = None
        # A fresh forward packet updates transport age, but several packets
        # in the same short burst cannot qualify as several observed cycles.
        if beat.cycle_ok and (
            self.last_recovery_sample is None
            or now - self.last_recovery_sample >= self.recovery_spacing
        ):
            self.good_run = min(self.recovery, self.good_run + 1)
            self.last_recovery_sample = now
        self.last_seq, self.last_rx, self.cycle_ok = beat.seq, now, beat.cycle_ok
        return "accepted"

    def state(self):
        if self.last_rx is None:
            return "UNKNOWN"
        age = self.clock() - self.last_rx
        if age >= self.hard:
            return "OFFLINE"
        if age >= self.soft or not self.cycle_ok:
            return "DEGRADED"
        return "HEALTHY" if self.good_run >= self.recovery else "RECOVERING"

    def rearm(self, *, local_permissives):
        """Call on a new authorised reset edge; only boolean True is a permit."""
        self.armed = self.state() == "HEALTHY" and local_permissives is True
        return self.armed

    def permit_remote(self, *, local_permissives):
        # Call every scan. A recovered heartbeat never sets this latch.
        if self.state() != "HEALTHY" or local_permissives is not True:
            self.armed = False
        return self.armed


class VirtualClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def demo():
    clock = VirtualClock()
    monitor = Monitor("session-01", clock=clock)
    start = 1_800_000_000
    timeline = (
        (0, None, None), (1, 1, 1), (2, 2, 2), (3, 3, 3),
        (4, 3, 4), (6.5, None, None), (9.5, None, None),
        (10, 4, 4), (11, 5, 11), (12, 6, 12), (13, 7, 13),
    )
    print("time_s,seq,result,state,remote_without_rearm")
    for elapsed, seq, created in timeline:
        clock.t = elapsed
        result = "tick" if seq is None else monitor.accept(
            Beat("session-01", seq, start + created), now_utc=start + elapsed)
        remote = monitor.permit_remote(local_permissives=True)
        print(f"{elapsed},{'' if seq is None else seq},{result},{monitor.state()},{remote}")


class Tests(unittest.TestCase):
    def setUp(self):
        self.clock = VirtualClock()
        self.monitor = Monitor("s1", clock=self.clock)

    def beat(self, seq, t, *, source=None, epoch="s1", cycle_ok=True):
        self.clock.t = t
        return self.monitor.accept(Beat(epoch, seq, t if source is None else source, cycle_ok),
                                   now_utc=t)

    def prime(self):
        for i in range(3):
            self.beat(i, i)

    def test_unknown_and_recovery(self):
        self.assertEqual(self.monitor.state(), "UNKNOWN")
        self.beat(0, 0)
        self.assertEqual(self.monitor.state(), "RECOVERING")
        self.prime()
        self.assertEqual(self.monitor.state(), "HEALTHY")

    def test_exact_boundaries(self):
        self.prime()
        for t, expected in ((5.49, "HEALTHY"), (5.5, "DEGRADED"), (8.5, "OFFLINE")):
            self.clock.t = t
            self.assertEqual(self.monitor.state(), expected)

    def test_duplicate_and_old_never_refresh(self):
        self.prime()
        self.assertEqual(self.beat(2, 4), "duplicate")
        self.assertEqual(self.beat(1, 5.5), "old_or_ambiguous")
        self.assertEqual(self.monitor.state(), "DEGRADED")

    def test_restart_does_not_auto_enrol(self):
        self.prime()
        self.assertEqual(self.beat(3, 8.5, epoch="s2"), "wrong_epoch")
        self.assertEqual(self.monitor.state(), "OFFLINE")

    def test_forward_sequence_but_late(self):
        self.prime()
        self.assertEqual(self.beat(3, 6, source=3), "outside_freshness_window")
        self.assertEqual(self.beat(3, 6, source=7), "outside_freshness_window")
        self.assertEqual(self.monitor.state(), "DEGRADED")

    def test_bad_then_requalify(self):
        self.prime()
        self.beat(3, 3, cycle_ok=False)
        self.assertEqual(self.monitor.state(), "DEGRADED")
        self.beat(4, 4)
        self.beat(5, 5)
        self.assertEqual(self.monitor.state(), "RECOVERING")
        self.beat(6, 6)
        self.assertEqual(self.monitor.state(), "HEALTHY")

    def test_gap_without_tick_resets_recovery(self):
        self.prime()
        self.beat(3, 7)
        self.assertEqual(self.monitor.state(), "RECOVERING")

    def test_sequence_gap_resets_recovery(self):
        self.prime()
        self.beat(4, 3)
        self.assertEqual(self.monitor.state(), "RECOVERING")

    def test_wrap_and_half_range(self):
        for t, seq in enumerate((U32 - 2, U32 - 1, 0)):
            self.assertEqual(self.beat(seq, t), "accepted")
        self.assertEqual(self.monitor.state(), "HEALTHY")
        self.assertEqual(self.beat(U32 // 2, 3), "old_or_ambiguous")

    def test_grouped_recovery_no_fast_health_or_rearm(self):
        self.prime()
        self.assertTrue(self.monitor.rearm(local_permissives=True))
        for seq, source in ((3, 8), (4, 8.5), (5, 9)):
            self.assertEqual(self.beat(seq, 9, source=source), "accepted")
        self.assertEqual(self.monitor.state(), "RECOVERING")
        self.assertFalse(self.monitor.rearm(local_permissives=True))
        self.clock.t = 10.5
        # Time passing alone cannot promote the same burst.
        self.assertEqual(self.monitor.state(), "RECOVERING")
        self.assertFalse(self.monitor.permit_remote(local_permissives=True))

    def test_paced_recovery_after_grouped_delivery(self):
        self.beat(1, 1)
        self.beat(2, 1)
        self.beat(3, 1.74)
        self.assertEqual(self.monitor.state(), "RECOVERING")
        self.beat(4, 1.75)
        self.beat(5, 2.49)
        self.assertEqual(self.monitor.state(), "RECOVERING")
        self.beat(6, 2.5)
        self.assertEqual(self.monitor.state(), "HEALTHY")
        self.assertFalse(self.monitor.permit_remote(local_permissives=True))

    def test_invalid_fields(self):
        self.assertEqual(self.beat(-1, 0), "invalid_seq")
        self.assertEqual(self.beat(True, 0), "invalid_seq")
        self.assertEqual(self.beat(1, 0, cycle_ok=1), "invalid_health")
        self.assertEqual(self.beat(1, 0, source=float("nan")), "outside_freshness_window")
        self.assertEqual(self.monitor.state(), "UNKNOWN")

    def test_local_permission_rejects_non_boolean_inputs(self):
        self.prime()
        for value in ("false", "true", 1, None, [True]):
            with self.subTest(value=value):
                self.assertIs(self.monitor.rearm(local_permissives=value), False)
                self.assertIs(self.monitor.rearm(local_permissives=True), True)
                self.assertIs(self.monitor.permit_remote(local_permissives=value), False)
                self.assertIs(self.monitor.permit_remote(local_permissives=True), False)

    def test_local_permission_and_manual_rearm(self):
        self.prime()
        self.assertFalse(self.monitor.permit_remote(local_permissives=True))
        self.assertFalse(self.monitor.rearm(local_permissives=False))
        self.assertTrue(self.monitor.rearm(local_permissives=True))
        self.assertTrue(self.monitor.permit_remote(local_permissives=True))
        for seq, t in ((3, 9), (4, 10), (5, 11)):
            self.beat(seq, t)  # No decision was called during the outage.
        self.assertEqual(self.monitor.state(), "HEALTHY")
        self.assertFalse(self.monitor.permit_remote(local_permissives=True))
        self.assertTrue(self.monitor.rearm(local_permissives=True))
        self.assertFalse(self.monitor.permit_remote(local_permissives=False))
        self.assertFalse(self.monitor.permit_remote(local_permissives=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true")
    if parser.parse_args().test:
        unittest.main(argv=["heartbeat"], verbosity=2)
    else:
        demo()
