from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
TOKEN = re.compile(r"[A-Z][A-Z0-9_]*")
KEY = re.compile(r"[a-z][a-z0-9_]*")


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("Duplicate mapping key")
        return result


def load(relative):
    return yaml.load((ROOT / relative).read_text(encoding="utf-8"), Loader=UniqueLoader)


class ContractTests(unittest.TestCase):
    def check_tokens(self, tokens, pattern):
        self.assertEqual(len(tokens), len(set(tokens)))
        self.assertTrue(all(pattern.fullmatch(token) for token in tokens))

    def test_serial_contracts(self):
        commands, events, errors = [
            load(f"contracts/{name}.yaml") for name in ("commands", "events", "error_codes")
        ]
        self.assertTrue(all(document["version"] == 1 for document in (commands, events, errors)))
        self.check_tokens(commands["commands"], TOKEN)
        self.check_tokens(events["events"], TOKEN)
        self.check_tokens(errors["codes"], TOKEN)
        for command in commands["commands"].values():
            self.assertIn(command["target"], {"esp", "uno", "both"})
            self.check_tokens(command["payload"], KEY)
        for fields in events["events"].values():
            self.check_tokens(fields, KEY)
        self.assertEqual(events["events"]["ACK"], ["command_id"])
        self.assertEqual(events["events"]["DONE"], ["command_id"])
        self.assertEqual(events["events"]["ERR"], ["command_id", "code"])

    def test_navigation_config_and_board_pinouts(self):
        nav = load("contracts/navigation.yaml")
        self.assertEqual(nav["line_pins"], [16, 17, 21, 32])
        self.assertLess(nav["gap_valid_mm"][1], nav["end_gap_mm"])
        self.assertLess(nav["end_gap_mm"], nav["group_gap_min_mm"])
        self.assertLess(nav["marker_mm_s"], nav["follow_mm_s"])
        self.assertFalse(nav["calibrated"])
        self.assertTrue(all(nav[name] is None for name in (
            "encoder_mm_per_pulse", "max_mission_distance_mm", "max_mission_duration_s"
        )))
        expected = {
            "esp32_navigation": [25, 26, 27, 33, 18, 19, *nav["line_pins"],
                                 23, 34, 22, 35, 13, 14, 36, 39, 4],
            "arduino_ptz": [9, 10, 4, 5, 6, 7, 2, 3, 13],
        }
        for board, pins in expected.items():
            header = ROOT / "firmware" / board / "include/board_config.h"
            definitions = header.read_text(encoding="utf-8").split("115200;", 1)[1]
            actual = [int(pin) for pin in re.findall(r"\b\d+\b", definitions)]
            self.assertEqual(actual, pins)
            self.assertEqual(len(actual), len(set(actual)))

    def test_openapi_draft_structure(self):
        spec = load("docs/api_contract.yaml")
        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertEqual(spec["components"]["securitySchemes"]["bearerAuth"]["scheme"], "bearer")
        self.assertEqual(spec["security"], [{"bearerAuth": []}])
        expected = {"/robots", "/missions", "/commands", "/edge/commands",
                    "/edge/command-results", "/edge/events", "/edge/captures", "/edge/telemetry"}
        self.assertEqual(set(spec["paths"]), expected)
        for path in spec["paths"].values():
            for method, operation in path.items():
                self.assertIn(method, {"get", "post"})
                self.assertIn("200", operation["responses"])
                if method == "post":
                    self.assertTrue(operation["requestBody"]["required"])
