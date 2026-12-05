import unittest

from sibline.cli import to_units, wallet_path
from sibline.core import COIN


class CliAmountTests(unittest.TestCase):
    def test_exact_decimal_conversion(self):
        self.assertEqual(to_units("1.23456789"), 123456789)
        self.assertEqual(to_units("1"), COIN)

    def test_rejects_more_than_eight_decimals(self):
        with self.assertRaises(SystemExit):
            to_units("0.000000001")

    def test_zero_fee_is_allowed_only_when_requested(self):
        with self.assertRaises(SystemExit):
            to_units("0")
        self.assertEqual(to_units("0", allow_zero=True), 0)

    def test_wallet_name_cannot_escape_wallet_directory(self):
        with self.assertRaises(SystemExit):
            wallet_path("../../outside")

    def test_rejects_negative_amount(self):
        with self.assertRaises(SystemExit):
            to_units("-1")


if __name__ == "__main__":
    unittest.main()
