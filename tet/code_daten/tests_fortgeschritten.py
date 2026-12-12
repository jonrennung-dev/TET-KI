import unittest
from dataclasses import dataclass

@dataclass
class Warenkorb:
    preise: list[float]

    def summe(self, rabatt: float = 0.0) -> float:
        if not 0 <= rabatt <= 1:
            raise ValueError("Rabatt muss zwischen 0 und 1 liegen")
        return round(sum(self.preise) * (1 - rabatt), 2)

class WarenkorbTests(unittest.TestCase):
    def test_rabatt(self):
        self.assertEqual(Warenkorb([10, 5.5]).summe(0.1), 13.95)

    def test_ungueltiger_rabatt(self):
        with self.assertRaises(ValueError):
            Warenkorb([10]).summe(2)

if __name__ == "__main__":
    unittest.main()
