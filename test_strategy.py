import unittest

from config import BotConfig
from strategy import calculate_margin_order_size


class DemoConfigTests(unittest.TestCase):
    def test_requires_credentials_for_demo_trading(self):
        with self.assertRaisesRegex(RuntimeError, "BINGX_API_KEY"):
            BotConfig().validate_for_trading()

    def test_rejects_live_mode_and_always_uses_vst_host(self):
        cfg = BotConfig(api_key="demo-key", secret_key="demo-secret", demo=False)
        self.assertEqual(cfg.base_url, "https://open-api-vst.bingx.com")
        with self.assertRaisesRegex(RuntimeError, "Live trading is disabled"):
            cfg.validate_for_trading()


class MarginSizingTests(unittest.TestCase):
    def test_sizes_from_available_margin_and_respects_caps(self):
        self.assertEqual(calculate_margin_order_size(1000, 100, 100, 0.6, 10, 10000), 6)
        self.assertEqual(calculate_margin_order_size(1000, 0, 100, 0.6, 10, 10000), 0)
        self.assertEqual(calculate_margin_order_size(1000, 100, 100, 0.6, 10, 200), 2)


if __name__ == "__main__":
    unittest.main()
