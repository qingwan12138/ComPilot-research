"""Tests for the experimental lane's bounded STOP policy."""
from types import SimpleNamespace
import unittest

from r33.stop_gate import StopGate


class SessionStub:
    def __init__(self):
        self.calls = []
        manager = SimpleNamespace(active_state="active", incumbent_state="inc", base_state="root",
                                  scores={"active": 1.0, "inc": 1.125, "root": 1.0})
        self.f = SimpleNamespace(manager=manager, budget=SimpleNamespace(http=3, candidates=2),
                                 serials={"active": 2, "inc": 1, "root": 0}, process=self.process)
        self.events = []
        self.sink = self.events.append
        self.stop_reason = "MODEL_STOP"

    def request(self):
        return {"state_id": f"S{self.f.serials[self.f.manager.active_state]}"}

    def process(self, reply, **callbacks):
        self.calls.append(reply)
        if reply["control"] == "REVERT_INCUMBENT":
            self.f.manager.active_state = "inc"
        elif reply["control"] == "RESET_ROOT":
            self.f.manager.active_state = "root"
        return []


class StopGateTests(unittest.TestCase):
    def make(self, legal, attach=True):
        session = SessionStub()
        gate = StopGate(session, legal_families=lambda state, allowance: legal.get(state, ())) if attach else None
        return session, gate

    def test_caps_two_rejections_then_accepts_stop(self):
        session, gate = self.make({"active": ("Tile",)})
        for _ in range(3):
            session.stop_reason = "MODEL_STOP"
            session.f.process({"control": "STOP"})
        self.assertEqual(gate.rejections, 2)
        self.assertEqual(session.calls, [{"control": "STOP"}])
        self.assertEqual(session.stop_reason, "MODEL_STOP")

    def test_accepts_stop_without_native_legal_families(self):
        session, gate = self.make({})
        session.f.process({"control": "STOP"})
        self.assertEqual(gate.rejections, 0)
        self.assertEqual(session.calls, [{"control": "STOP"}])
        self.assertNotIn("stop_gate_feedback", session.request())

    def test_enforces_paid_budget_thresholds(self):
        for http, candidates in ((8, 0), (1, 10)):
            with self.subTest(http=http, candidates=candidates):
                session, gate = self.make({"active": ("Parallelize",)})
                session.f.budget.http, session.f.budget.candidates = http, candidates
                session.f.process({"control": "STOP"})
                self.assertEqual(gate.rejections, 0)
                self.assertEqual(session.calls, [{"control": "STOP"}])

    def test_reverts_and_injects_one_shot_neutral_feedback(self):
        session, gate = self.make({"inc": ("Tile", "Unroll")})
        session.f.process({"control": "STOP"})
        self.assertEqual(gate.rejections, 1)
        self.assertEqual(session.calls, [{"control": "REVERT_INCUMBENT"}])
        self.assertFalse(hasattr(session, "stop_reason"))
        request = session.request()
        self.assertEqual(request["state_id"], "S1")
        self.assertIn("1.1250x", request["stop_gate_feedback"])
        self.assertIn("Tile, Unroll", request["stop_gate_feedback"])
        self.assertNotIn("stop_gate_feedback", session.request())

    def test_unattached_arm_c_still_accepts_stop(self):
        session, _ = self.make({}, attach=False)
        self.make({"active": ("Tile",)})
        session.f.process({"control": "STOP"})
        self.assertEqual(session.calls, [{"control": "STOP"}])
        self.assertNotIn("stop_gate_feedback", session.request())


if __name__ == "__main__":
    unittest.main()
