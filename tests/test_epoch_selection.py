import unittest

from atc_train.selection import EpochSelection


class EpochSelectionTests(unittest.TestCase):
    def test_plateau_stops_after_two_epochs_and_preserves_lowest_wer(self):
        selection = EpochSelection(0.300)
        selection.observe(650, 0.299)
        self.assertFalse(selection.stop)
        selection.observe(1300, 0.298)
        self.assertTrue(selection.stop)
        self.assertEqual(selection.best_step, 1300)

    def test_meaningful_improvement_resets_patience(self):
        selection = EpochSelection(0.300)
        selection.observe(650, 0.298)
        selection.observe(1300, 0.295)
        selection.observe(1950, 0.296)
        self.assertFalse(selection.stop)
        self.assertEqual(selection.stale_epochs, 1)
        self.assertEqual(selection.best_step, 1300)

    def test_invalid_metric_is_rejected(self):
        selection = EpochSelection(0.300)
        with self.assertRaisesRegex(ValueError, "invalid word error rate"):
            selection.observe(650, float("nan"))
