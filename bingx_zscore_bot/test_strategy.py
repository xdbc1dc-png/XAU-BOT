import unittest

from strategy import calculate_margin_order_size


class MarginSizingTests(unittest.TestCase):
    def test_sizes_from_available_margin_and_respects_caps(self):
        self.assertEqual(calculate_margin_order_size(1000, 100, 100, 0.6, 10, 10000), 6)
        self.assertEqual(calculate_margin_order_size(1000, 0, 100, 0.6, 10, 10000), 0)
        self.assertEqual(calculate_margin_order_size(1000, 100, 100, 0.6, 10, 200), 2)


if __name__ == "__main__":
    unittest.main()
