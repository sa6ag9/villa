"""Regression tests for interrupted cross-scroll comparisons, with no network."""

import unittest

from comparator import restore_reads


class Resume(unittest.TestCase):
    def setUp(self):
        self.fit = {"0/0/0": "a", "0/0/1": "b"}
        self.guided = {"0/0/1": "b", "0/0/2": "c"}
        self.all_reads = {**self.fit, **self.guided}

    def test_two_footprints_and_idempotent_resume(self):
        seen = {}
        for _ in range(2):
            restore_reads(seen, self.fit, self.guided, self.fit, self.all_reads)
            self.assertEqual(seen, self.all_reads)

    def test_subset_keeps_production_only_blocks(self):
        seen = {}
        restore_reads(seen, self.fit, {"0/0/1": "b"}, self.fit, self.fit)
        self.assertEqual(seen, self.fit)

    def test_changed_fit_block(self):
        with self.assertRaisesRegex(ValueError, "source on resume"):
            restore_reads({}, {"0/0/0": "bad"}, self.guided, self.fit, self.all_reads)

    def test_additional_block_cannot_be_used_by_production(self):
        with self.assertRaisesRegex(ValueError, "source on resume"):
            restore_reads({}, self.all_reads, self.guided, self.fit, self.all_reads)

    def test_missing_reference_key_is_not_an_implicit_zero(self):
        with self.assertRaisesRegex(ValueError, "source on resume"):
            restore_reads({}, self.fit, {"0/1/0": None}, self.fit, self.all_reads)

    def test_conflicting_unpinned_block(self):
        with self.assertRaisesRegex(ValueError, "inconsistent source"):
            restore_reads({}, self.fit, {"0/0/0": "changed"}, self.fit, None)


if __name__ == "__main__":
    unittest.main()
