import unittest

from consume import classify_closed, classify_union


class ConsumeTests(unittest.TestCase):
    def test_closed_uses_the_discriminator(self):
        self.assertEqual(classify_closed({"kind": "rejected", "prescriptionId": "rx-1"}), "rejected")

    def test_closed_rejects_an_unknown_kind(self):
        with self.assertRaises(ValueError):
            classify_closed({"kind": "expired", "prescriptionId": "rx-1"})

    def test_closed_rejects_a_missing_kind(self):
        with self.assertRaises(ValueError):
            classify_closed({"prescriptionId": "rx-1", "pharmacy": "x"})

    def test_union_is_recognised_by_its_properties(self):
        self.assertEqual(classify_union({"prescriptionId": "rx-1", "pharmacy": "x", "at": "t"}), "dispensed")
        self.assertEqual(classify_union({"prescriptionId": "rx-1", "code": "c", "reason": "r"}), "rejected")
        self.assertEqual(classify_union({"prescriptionId": "rx-1", "question": "q"}), "referred")

    def test_union_with_no_marker_is_an_error(self):
        with self.assertRaises(ValueError):
            classify_union({"prescriptionId": "rx-1"})

    def test_union_with_two_markers_is_an_error(self):
        with self.assertRaises(ValueError):
            classify_union({"prescriptionId": "rx-1", "reason": "r", "question": "q"})

    def test_a_new_case_is_silent_in_neither_format(self):
        # A fourth case the consumer has never seen must fail loudly in both formats.
        with self.assertRaises(ValueError):
            classify_closed({"kind": "expired", "prescriptionId": "rx-1", "expiredOn": "2026-10-01"})
        with self.assertRaises(ValueError):
            classify_union({"prescriptionId": "rx-1", "expiredOn": "2026-10-01"})


if __name__ == "__main__":
    unittest.main()
