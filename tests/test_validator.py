import json
import unittest
from pathlib import Path

from labdsl.validator import ValidationError, load_experiment, validate_experiment


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "demo_experiment.json"


class ValidatorTests(unittest.TestCase):
    def test_sample_is_valid(self) -> None:
        data = load_experiment(SAMPLE)
        self.assertEqual(data["version"], "1.0")

    def test_unknown_action_reference_is_rejected(self) -> None:
        with SAMPLE.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        data["procedures"][0]["steps"][0]["ref"] = "not_exists"
        with self.assertRaises(ValidationError):
            validate_experiment(data)

    def test_duplicate_device_id_is_rejected(self) -> None:
        with SAMPLE.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        data["devices"].append(data["devices"][0])
        with self.assertRaises(ValidationError):
            validate_experiment(data)


if __name__ == "__main__":
    unittest.main()
