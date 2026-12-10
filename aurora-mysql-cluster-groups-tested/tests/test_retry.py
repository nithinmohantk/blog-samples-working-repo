import unittest

import retry
from retry import AmbiguousCommit, run_in_transaction


class Err(Exception):
    pass


class Conn:
    def __init__(self, log):
        self.log, self.closed = log, False

    def begin(self): self.log.append("begin")
    def commit(self): self.log.append("commit")
    def rollback(self): self.log.append("rollback")
    def close(self): self.closed = True


class RetryTests(unittest.TestCase):
    def setUp(self):
        retry.time.sleep = lambda _: None
        self.log, self.made = [], []

    def connect(self):
        conn = Conn(self.log)
        self.made.append(conn)
        return conn

    def failing(self, codes):
        codes = list(codes)

        def work(conn):
            if codes:
                raise Err(codes.pop(0), "x")
            return "done"
        return work

    def test_moving_object_is_retried_on_the_same_connection(self):
        self.assertEqual(run_in_transaction(self.connect, self.failing([63927, 63927])), "done")
        self.assertEqual(len(self.made), 1)
        self.assertEqual(self.log.count("rollback"), 2)

    def test_rolled_back_transaction_is_retried(self):
        self.assertEqual(run_in_transaction(self.connect, self.failing([63928, 1180])), "done")

    def test_lost_connection_is_ambiguous_unless_idempotent(self):
        with self.assertRaises(AmbiguousCommit):
            run_in_transaction(self.connect, self.failing([2013]))
        self.assertEqual(run_in_transaction(self.connect, self.failing([2013]), idempotent=True), "done")
        self.assertTrue(self.made[-2].closed)

    def test_other_errors_are_raised_after_rollback(self):
        with self.assertRaises(Err):
            run_in_transaction(self.connect, self.failing([1062]))
        self.assertEqual(self.log[-1], "rollback")

    def test_negative_codes_from_a_signed_decode_are_folded_back(self):
        self.assertEqual(retry.code_of(Err(-1609, "x")), 63927)
        self.assertEqual(retry.code_of(Err(-1608, "x")), 63928)
        self.assertEqual(run_in_transaction(self.connect, self.failing([-1609, -1608])), "done")

    def test_attempts_are_bounded(self):
        with self.assertRaises(Err):
            run_in_transaction(self.connect, self.failing([1412] * 20), attempts=3)
        self.assertEqual(self.log.count("begin"), 3)

    def test_stats_count_codes(self):
        stats = {}
        run_in_transaction(self.connect, self.failing([63927, 1412, 63927]), stats=stats)
        self.assertEqual(stats, {63927: 2, 1412: 1})

    def test_holder_keeps_the_connection_between_calls(self):
        holder = {}
        run_in_transaction(self.connect, self.failing([]), holder=holder)
        run_in_transaction(self.connect, self.failing([]), holder=holder)
        self.assertEqual(len(self.made), 1)


if __name__ == "__main__":
    unittest.main()
