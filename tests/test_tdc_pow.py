import hashlib
import unittest

from cyg_monitor_simple import TDC


class TDCPowTests(unittest.TestCase):
    def test_get_pa_calc_finds_match(self) -> None:
        prefix = "unit-test-prefix-"
        target = hashlib.md5(f"{prefix}5".encode("utf-8")).hexdigest()
        pa, cost_ms = TDC.get_pa_calc(prefix, target)
        self.assertEqual(pa, f"{prefix}5")
        self.assertGreaterEqual(cost_ms, 0)

    def test_get_pa_calc_times_out_for_unreachable_target(self) -> None:
        with self.assertRaises(TimeoutError):
            TDC.get_pa_calc(
                prefix="unit-test-prefix-",
                md5_str="definitely-not-an-md5-match",
                max_attempts=100,
                max_seconds=0.001,
            )


if __name__ == "__main__":
    unittest.main()
