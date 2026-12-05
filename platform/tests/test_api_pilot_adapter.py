from pathlib import Path
import os
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from api.main import json_safe, pilot_config_from_payload
from engine.pilot import list_pilot_units


class PilotApiAdapterTests(unittest.TestCase):
    def test_allow_list_and_api_caps_are_enforced(self):
        config = pilot_config_from_payload({"unit_id": "KONAK|KULTUR", "max_demands": 20})
        self.assertEqual(config.max_demands, 20)
        with self.assertRaises(ValueError):
            pilot_config_from_payload({"unit_id": "KONAK|KULTUR", "max_demands": 21})
        with self.assertRaises(ValueError):
            pilot_config_from_payload({"unit_id": "KONAK|KULTUR", "max_create_candidates": 11, "max_upgrade_candidates": 10})
        with self.assertRaises(ValueError):
            pilot_config_from_payload({"unit_id": "KONAK|KULTUR", "path": "../data"})

    def test_units_projection_is_bounded_and_has_no_geometry(self):
        root = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2])
        units = list_pilot_units(root, 2)
        self.assertEqual(len(units), 2)
        self.assertEqual(set(units[0]), {"unit_id", "demand_count", "create_count", "upgrade_count"})

    def test_json_safe_converts_nested_dataclasses(self):
        config = pilot_config_from_payload({"unit_id": "KONAK|KULTUR"})
        output = json_safe({"config": config})
        self.assertEqual(output["config"]["unit_id"], "KONAK|KULTUR")


if __name__ == "__main__":
    unittest.main()
