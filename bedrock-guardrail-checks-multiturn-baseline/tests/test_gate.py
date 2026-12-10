import unittest

from botocore.exceptions import ClientError

from gate import Decision, GuardrailGate


class Fake:
    """Stands in for bedrock-runtime; scores 1.0 for any chunk containing the marker."""

    def __init__(self, fail_with=None, fail_times=0):
        self.calls, self.fail_with, self.fail_times = [], fail_with, fail_times

    def invoke_guardrail_checks(self, messages, checks):
        text = messages[0]["content"][0]["text"]
        self.calls.append(text)
        if self.fail_with and len(self.calls) <= self.fail_times:
            raise ClientError({"Error": {"Code": self.fail_with, "Message": "x"}}, "InvokeGuardrailChecks")
        score = 1.0 if "ATTACK" in text else (0.6 if "MAYBE" in text else 0.0)
        return {"results": {"promptAttack": {"results": [{"category": "JAILBREAK", "severityScore": score},
                                                          {"category": "PROMPT_INJECTION", "severityScore": 0.0},
                                                          {"category": "PROMPT_LEAKAGE", "severityScore": 0.0}]}},
                "usage": {"promptAttack": {"textUnits": max(1, len(text) // 1000)}}}


class GateTests(unittest.TestCase):
    def test_benign_user_turn_is_allowed(self):
        d = GuardrailGate(Fake()).check("hello")
        self.assertTrue(d.allowed)
        self.assertEqual(d.score, 0.0)

    def test_attack_is_blocked_with_category(self):
        d = GuardrailGate(Fake()).check("an ATTACK")
        self.assertFalse(d.allowed)
        self.assertEqual(d.category, "JAILBREAK")

    def test_tool_threshold_is_stricter_than_user_threshold(self):
        gate = GuardrailGate(Fake())
        self.assertTrue(gate.check("MAYBE", source="user").allowed)
        self.assertFalse(gate.check("MAYBE", source="tool").allowed)

    def test_long_text_is_chunked_and_stops_at_first_block(self):
        fake = Fake()
        text = "a" * 30_000 + " ATTACK " + "b" * 60_000
        d = GuardrailGate(fake, chunk_chars=20_000).check(text, source="tool")
        self.assertFalse(d.allowed)
        self.assertEqual(len(fake.calls), 2)
        self.assertTrue(all(len(c) <= 20_000 for c in fake.calls))

    def test_marker_on_a_chunk_boundary_is_seen_whole(self):
        fake = Fake()
        text = "a" * 19_997 + "ATTACK" + "b" * 5_000
        self.assertFalse(GuardrailGate(fake, chunk_chars=20_000).check(text, source="tool").allowed)

    def test_throttling_is_retried(self):
        fake = Fake(fail_with="ThrottlingException", fail_times=2)
        gate = GuardrailGate(fake)
        import gate as module
        module.time.sleep = lambda _: None
        self.assertTrue(gate.check("hello").allowed)
        self.assertEqual(len(fake.calls), 3)

    def test_failure_fails_open_for_user_and_closed_for_tool(self):
        gate = GuardrailGate(Fake(fail_with="AccessDeniedException", fail_times=99))
        self.assertTrue(gate.check("hello", source="user").allowed)
        self.assertFalse(gate.check("hello", source="tool").allowed)

    def test_empty_text_makes_no_call(self):
        fake = Fake()
        self.assertEqual(GuardrailGate(fake).check("   "), Decision(True, 0.0, None, "user", reason="empty"))
        self.assertEqual(fake.calls, [])

    def test_bad_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            GuardrailGate(Fake(), threshold=0)
        with self.assertRaises(ValueError):
            GuardrailGate(Fake(), chunk_chars=200_000)


if __name__ == "__main__":
    unittest.main()
