from __future__ import annotations

import copy
import json
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import requests
from click.testing import CliRunner

from pokescan import (
    ApiSettings,
    CardCondition,
    ConfigurationError,
    MatchingError,
    NetworkError,
    ParsingError,
    PricingError,
    SearchCriteria,
    SearchError,
    build_report,
    match_cards,
)
from pokescan.cli import main
from pokescan.http import HttpClient
from pokescan.pokemon_api import PokemonTCGClient, card_from_api
from pokescan.presentation import price_summary
from pokescan.tcgplayer import TCGplayerClient, condition_prices_from_api


def card_payload() -> dict:
    """Synthetic pricing data for a known physical card identification example."""
    return {
        "id": "gym2-58",
        "name": "Sabrina's Haunter",
        "number": "58",
        "rarity": "Uncommon",
        "set": {
            "id": "gym2",
            "name": "Gym Challenge",
            "printedTotal": 132,
            "total": 133,
            "releaseDate": "2000/10/16",
        },
        "tcgplayer": {
            "url": "https://www.tcgplayer.com/redirect/synthetic",
            "prices": {"normal": {"market": 2.5}},
        },
    }


def history_payload() -> dict:
    return {
        "result": [
            {
                "variant": "Normal",
                "condition": "Near Mint",
                "skuId": 456,
                "buckets": [
                    {
                        "marketPrice": "2.50",
                        "lowSalePrice": "0",
                        "highSalePrice": "3.00",
                        "quantitySold": "4",
                        "transactionCount": 3,
                        "bucketStartDate": "2026-01-01",
                    }
                ],
            }
        ]
    }


def response(payload=None, status=200, url="https://example.test/"):
    result = Mock(spec=requests.Response)
    result.status_code = status
    result.url = url
    result.json.return_value = payload
    if status >= 400:
        result.raise_for_status.side_effect = requests.HTTPError("provider detail")
    return result


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.card = card_from_api(card_payload())

    def test_core_imports_without_click_or_io(self):
        script = """
import importlib.abc
import sys
class NoClick(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname == 'click' or fullname.startswith('click.'):
            raise AssertionError('core imported Click')
sys.meta_path.insert(0, NoClick())
import pokescan
import pokescan.service
assert 'click' not in sys.modules
"""
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_normalization_preserves_printed_and_api_total(self):
        self.assertEqual(self.card.set.printed_total, 132)
        self.assertEqual(self.card.set.total, 133)
        self.assertEqual(self.card.variants[0].market_price, 2.5)
        self.assertEqual(
            len(
                match_cards(
                    [self.card], SearchCriteria(self.card.name, "58", 132)
                ).candidates
            ),
            1,
        )
        self.assertEqual(
            len(
                match_cards(
                    [self.card], SearchCriteria(self.card.name, "58", 133)
                ).candidates
            ),
            0,
        )

    def test_ambiguity_is_data_and_each_card_can_be_priced(self):
        other = copy.deepcopy(card_payload())
        other["id"] = "synthetic-second-printing"
        result = match_cards(
            [self.card, card_from_api(other)], SearchCriteria(self.card.name)
        )
        self.assertTrue(result.ambiguous)
        client = Mock(spec=TCGplayerClient)
        client.resolve_product.return_value = (
            123,
            "https://www.tcgplayer.com/product/123",
        )
        client.fetch_condition_prices.return_value = condition_prices_from_api(
            history_payload()
        )
        reports = [
            build_report(candidate.card, client) for candidate in result.candidates
        ]
        self.assertEqual(
            [item.pokemon_tcg_id for item in reports], [self.card.id, other["id"]]
        )

    def test_report_preserves_existing_json_fields(self):
        client = Mock(spec=TCGplayerClient)
        client.resolve_product.return_value = (
            123,
            "https://www.tcgplayer.com/product/123",
        )
        client.fetch_condition_prices.return_value = condition_prices_from_api(
            history_payload()
        )
        report = build_report(self.card, client)
        data = json.loads(json.dumps(report.to_dict()))
        self.assertEqual(data["pokemon_tcg_id"], "gym2-58")
        self.assertEqual(data["printed_total"], 132)
        self.assertEqual(data["total"], 133)
        self.assertEqual(data["pokemon_api_market_prices"], {"normal": 2.5})
        self.assertEqual(data["condition_prices"][0]["condition"], "Near Mint")
        self.assertEqual(data["condition_prices"][0]["low_sale_price"], 0)
        self.assertEqual(data["condition_prices"][0]["sku_id"], "456")

    def test_no_product_link_does_not_request_condition_prices(self):
        payload = card_payload()
        payload.pop("tcgplayer")
        session = Mock(spec=requests.Session)
        report = build_report(
            card_from_api(payload), TCGplayerClient(HttpClient(session))
        )
        self.assertIsNone(report.tcgplayer_product_id)
        self.assertEqual(report.condition_prices, [])
        session.get.assert_not_called()

    def test_missing_prices_are_not_rendered_as_zero(self):
        payload = history_payload()
        payload["result"][0]["buckets"] = []
        client = Mock(spec=TCGplayerClient)
        client.resolve_product.return_value = (123, None)
        client.fetch_condition_prices.return_value = condition_prices_from_api(payload)
        text = price_summary(build_report(self.card, client))
        self.assertIn("N/A", text)
        self.assertNotIn("$0.00", text)

    def test_condition_types_preserve_unknown_provider_labels(self):
        prices = condition_prices_from_api(history_payload())
        self.assertIs(prices[0].condition, CardCondition.NEAR_MINT)
        payload = history_payload()
        payload["result"][0]["condition"] = "Provider special label"
        self.assertEqual(
            condition_prices_from_api(payload)[0].condition, "Provider special label"
        )

    def test_explicit_configuration_and_matching_errors(self):
        with self.assertRaises(ConfigurationError):
            ApiSettings.from_environ({})
        self.assertNotIn("synthetic-key", repr(ApiSettings("synthetic-key")))
        with self.assertRaises(MatchingError):
            SearchCriteria(" ")
        with self.assertRaises(MatchingError):
            SearchCriteria("Slowbro", printed_total=0)

    def test_invalid_provider_shapes_are_parsing_errors(self):
        for payload in ({}, {"id": "x", "name": "x", "number": "1", "set": []}):
            with self.subTest(payload=payload), self.assertRaises(ParsingError):
                card_from_api(payload)
        for payload in ({}, {"result": [None]}, {"result": [{"buckets": [None]}]}):
            with self.subTest(payload=payload), self.assertRaises(ParsingError):
                condition_prices_from_api(payload)

    def test_invalid_prices_are_pricing_errors(self):
        for value in ("bad", "NaN", "Infinity", -1):
            payload = history_payload()
            payload["result"][0]["buckets"][0]["marketPrice"] = value
            with self.subTest(value=value), self.assertRaises(PricingError):
                condition_prices_from_api(payload)

    def test_normalized_optional_metadata_has_declared_types(self):
        for path in (("rarity",), ("set", "releaseDate"), ("tcgplayer", "url")):
            payload = card_payload()
            target = payload
            for field in path[:-1]:
                target = target[field]
            target[path[-1]] = {"unexpected": "object"}
            with self.subTest(path=path), self.assertRaises(ParsingError):
                card_from_api(payload)
        payload = history_payload()
        payload["result"][0]["buckets"][0]["bucketStartDate"] = 123
        with self.assertRaises(ParsingError):
            condition_prices_from_api(payload)

    def test_network_and_json_failures_are_classified(self):
        session = Mock(spec=requests.Session)
        session.get.side_effect = requests.Timeout("raw provider error")
        with self.assertRaises(NetworkError):
            PokemonTCGClient(ApiSettings("synthetic-key"), HttpClient(session)).search(
                "Slowbro"
            )
        session.get.side_effect = None
        bad_json = response()
        bad_json.json.side_effect = ValueError("malformed")
        session.get.return_value = bad_json
        with self.assertRaises(ParsingError):
            PokemonTCGClient(ApiSettings("synthetic-key"), HttpClient(session)).search(
                "Slowbro"
            )

    def test_query_rejection_is_a_search_error(self):
        session = Mock(spec=requests.Session)
        session.get.return_value = response(status=400)
        with self.assertRaises(SearchError):
            PokemonTCGClient(ApiSettings("synthetic-key"), HttpClient(session)).search(
                "Slowbro"
            )


class CliTests(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_existing_lookup_to_condition_price_pipeline_offline(self):
        replies = [
            response({"data": [card_payload()]}),
            response({"data": [card_payload()]}),
            response(url="https://www.tcgplayer.com/product/123/synthetic"),
            response(history_payload()),
        ]
        with patch("requests.Session.get", side_effect=replies) as get:
            result = self.runner.invoke(
                main,
                [
                    "--name",
                    "Sabrina's Haunter",
                    "--number",
                    "58",
                    "--set-total",
                    "132",
                    "--json-only",
                ],
                env={"POKEMON_TCG_API_KEY": "synthetic-key"},
            )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(get.call_count, 4)
        data = json.loads(result.stdout)
        self.assertEqual(data["pokemon_tcg_id"], "gym2-58")
        self.assertEqual(data["tcgplayer_product_id"], 123)
        self.assertEqual(data["condition_prices"][0]["market_price"], 2.5)
        self.assertEqual(result.stderr, "")

    def test_ambiguous_candidates_do_not_fetch_prices_or_exit_with_an_error(self):
        other = copy.deepcopy(card_payload())
        other["id"] = "other"
        with patch(
            "requests.Session.get",
            return_value=response({"data": [card_payload(), other]}),
        ) as get:
            result = self.runner.invoke(
                main,
                ["--name", "Sabrina's Haunter", "--json-only"],
                env={"POKEMON_TCG_API_KEY": "synthetic-key"},
            )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(get.call_count, 2)
        self.assertTrue(json.loads(result.stdout)["ambiguous"])
        self.assertEqual(len(json.loads(result.stdout)["candidates"]), 2)

    def test_compact_output_preserves_grouping_and_color_thresholds(self):
        payload = history_payload()
        payload["result"] = []
        for label, price in (
            ("Near Mint", 25),
            ("Lightly Played", 10),
            ("Damaged", 2.5),
        ):
            row = history_payload()["result"][0]
            row["condition"] = label
            row["buckets"][0]["marketPrice"] = price
            payload["result"].append(row)
        replies = [
            response({"data": [card_payload()]}),
            response({"data": [card_payload()]}),
            response(url="https://www.tcgplayer.com/product/123/synthetic"),
            response(payload),
        ]
        with patch("requests.Session.get", side_effect=replies):
            result = self.runner.invoke(
                main,
                ["--name", "Sabrina's Haunter"],
                env={"POKEMON_TCG_API_KEY": "synthetic-key"},
                color=True,
            )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("\x1b[36m\x1b[1mSabrina's Haunter", result.stdout)
        self.assertEqual(result.stdout.count("\x1b[35m\x1b[1mNormal"), 1)
        self.assertIn("\x1b[32m\x1b[1m$25.00", result.stdout)
        self.assertIn("\x1b[33m\x1b[1m$10.00", result.stdout)
        self.assertIn("\x1b[31m\x1b[1m$2.50", result.stdout)

    def test_json_stays_undecorated_with_color_and_diagnostics_enabled(self):
        replies = [
            response({"data": [card_payload()]}),
            response({"data": [card_payload()]}),
            response(url="https://www.tcgplayer.com/product/123/synthetic"),
            response(history_payload()),
        ]
        with patch("requests.Session.get", side_effect=replies):
            result = self.runner.invoke(
                main,
                ["--name", "Sabrina's Haunter", "--json-only", "--verbose"],
                env={"POKEMON_TCG_API_KEY": "synthetic-key"},
                color=True,
            )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(json.loads(result.stdout)["pokemon_tcg_id"], "gym2-58")
        self.assertNotIn("\x1b", result.stdout)
        self.assertIn("[debug]", result.stderr)

    def test_domain_failures_are_clean_cli_errors(self):
        with patch(
            "requests.Session.get",
            side_effect=requests.Timeout("sensitive provider detail"),
        ):
            result = self.runner.invoke(
                main,
                ["--name", "Slowbro"],
                env={"POKEMON_TCG_API_KEY": "synthetic-key"},
            )
        self.assertEqual(result.exit_code, 1)
        self.assertIn("Unable to contact", result.stderr)
        self.assertNotIn("sensitive", result.output)
        self.assertNotIn("synthetic-key", result.output)
        self.assertNotIn("Traceback", result.output)

    def test_all_entry_points_retain_help_without_configuration(self):
        for entry in (["pokescan.py"], ["-m", "pokescan"]):
            with self.subTest(entry=entry):
                result = subprocess.run(
                    [sys.executable, *entry, "--help"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("--json-only", result.stdout)


if __name__ == "__main__":
    unittest.main()
