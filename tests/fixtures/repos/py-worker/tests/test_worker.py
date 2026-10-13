import unittest

from worker import handle_order


class HandleOrderTest(unittest.TestCase):
    def test_returns_cents(self):
        self.assertEqual(handle_order({"amountCents": 1200}), 1200)


if __name__ == "__main__":
    unittest.main()
