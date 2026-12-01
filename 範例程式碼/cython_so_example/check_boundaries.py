"""Run after building or installing the native extension."""
from array import array
import unittest

from fastmath import add_range, weighted_sum


class FastmathBoundaries(unittest.TestCase):
    def test_small_odd_even_and_zero(self):
        for n in (0, 1, 2, 3, 100, 101):
            with self.subTest(n=n):
                self.assertEqual(add_range(n), sum(range(n + 1)))

    def test_negative(self):
        with self.assertRaises(ValueError):
            add_range(-1)

    def test_valid_64_bit_boundary(self):
        for n in (3_037_000_500, 4_294_967_295):
            with self.subTest(n=n):
                self.assertEqual(add_range(n), n * (n + 1) // 2)

    def test_first_overflow_on_signed_64_bit_platform(self):
        # The sample targets platforms whose signed long long is 64 bits.
        for n in (4_294_967_296, (1 << 63) - 1):
            with self.subTest(n=n):
                with self.assertRaises(OverflowError):
                    add_range(n)

    def test_weighted_sum_smoke(self):
        self.assertEqual(weighted_sum(array("d", [1, 2, 3]), 0.5), 3.0)


if __name__ == "__main__":
    unittest.main()
