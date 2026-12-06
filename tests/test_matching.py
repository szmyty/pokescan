from __future__ import annotations

import copy
import json
import unittest
from unittest.mock import Mock, patch

import requests
from click.testing import CliRunner
from test_core import card_payload, history_payload, response

from pokescan import (
    ApiSettings,
    MatchingError,
    SearchCriteria,
    SearchError,
    match_cards,
    normalize_name,
    normalize_number,
)
from pokescan.cli import main
from pokescan.http import HttpClient
from pokescan.pokemon_api import PokemonTCGClient, card_from_api, search_queries


def printing(card_id, name, number, set_name, printed_total, total, year, symbol=None):
    payload = card_payload()
    payload.update(id=card_id, name=name, number=number)
    payload["set"].update(
        id=card_id.split("-")[0],
        name=set_name,
        printedTotal=printed_total,
        total=total,
        releaseDate=f"{year}/01/01" if year else None,
        images={"symbol": symbol},
    )
    payload["tcgplayer"]["url"] = f"https://www.tcgplayer.com/redirect/{card_id}"
    return payload


def houndooms():
    return [
        printing("neo3-8", "Houndoom", "8", "Neo Revelation", 64, 66, 2001),
        printing("sv6pt5-8", "Houndoom", "8", "Shrouded Fable", 64, 99, 2024),
    ]


class MatchingTests(unittest.TestCase):
    def test_trainer_owned_names_and_punctuation_normalize(self):
        card = card_from_api(card_payload())
        for name in ("Sabrina’s Haunter", "SABRINA ' S HAUNTER", "Sabrinaʼs Haunter"):
            with self.subTest(name=name):
                result = match_cards([card], SearchCriteria(name, "058", 132))
                self.assertEqual(
                    [item.card.id for item in result.candidates], ["gym2-58"]
                )
                self.assertIn("normalized exact name", result.candidates[0].reasons)
        self.assertEqual(normalize_name("Mr. Mime"), normalize_name("MR MIME"))
        self.assertEqual(normalize_name("Flabébé"), normalize_name("Flabebe"))

    def test_gender_and_star_symbols_remain_semantically_distinct(self):
        for first, second in (
            ("Nidoran♀", "Nidoran♂"),
            ("Crobat ★", "Crobat"),
            ("Crobat ★", "Crobat ☆"),
        ):
            cards = [
                card_from_api(printing("a-1", first, "1", "Set", 10, 10, 2020)),
                card_from_api(printing("b-1", second, "1", "Set", 10, 10, 2020)),
            ]
            with self.subTest(first=first, second=second):
                result = match_cards(cards, SearchCriteria(first))
                self.assertEqual([item.card.id for item in result.candidates], ["a-1"])
                self.assertEqual([item.card.id for item in result.rejected], ["b-1"])
        self.assertEqual(normalize_name("Nidoran ♀"), normalize_name("NIDORAN♀"))

    def test_breakpoint_slowbro_uses_the_physical_denominator(self):
        good = printing("xy9-20", "Slowbro", "20", "BREAKpoint", 122, 123, 2016)
        wrong = printing("other-20", "Slowbro", "20", "Other", 123, 122, 2020)
        result = match_cards(
            [card_from_api(good), card_from_api(wrong)],
            SearchCriteria("Slowbro", "20", 122),
        )
        self.assertEqual([item.card.id for item in result.candidates], ["xy9-20"])
        self.assertIn("printed denominator", result.rejected[0].reasons[0])

    def test_unknown_printed_total_never_falls_back_to_api_total(self):
        payload = printing("x-20", "Slowbro", "20", "Set", None, 122, 2020)
        result = match_cards(
            [card_from_api(payload)], SearchCriteria("Slowbro", "20", 122)
        )
        self.assertFalse(result.candidates)
        self.assertIn("API total is not a substitute", result.rejected[0].reasons[0])

    def test_alphanumeric_and_zero_padded_card_numbers(self):
        for stored, query in (
            ("SM210", "sm0210"),
            ("TG01", "tg1"),
            ("001", "1"),
            ("SWSH020", "swsh 20"),
        ):
            card = card_from_api(
                printing("promo-1", "Pikachu", stored, "Promos", 1, 2, 2020)
            )
            with self.subTest(stored=stored, query=query):
                self.assertEqual(
                    len(
                        match_cards([card], SearchCriteria("Pikachu", query)).candidates
                    ),
                    1,
                )
        self.assertNotEqual(normalize_number("TG01"), normalize_number("GG01"))

    def test_houndoom_ambiguity_is_retained_until_supported_hints_disambiguate(self):
        cards = [card_from_api(item) for item in houndooms()]
        result = match_cards(cards, SearchCriteria("Houndoom", "8", 64))
        self.assertTrue(result.ambiguous)
        self.assertEqual(len(result.candidates), 2)
        for criteria, expected in (
            (SearchCriteria("Houndoom", "8", 64, set_name="NEO REVELATION"), "neo3-8"),
            (SearchCriteria("Houndoom", "8", 64, year=2024), "sv6pt5-8"),
        ):
            with self.subTest(criteria=criteria):
                self.assertEqual(
                    [c.card.id for c in match_cards(cards, criteria).candidates],
                    [expected],
                )

    def test_missing_optional_metadata_is_unverified_and_never_guessed(self):
        payloads = houndooms()
        payloads[1]["set"]["releaseDate"] = "unknown-date"
        cards = [card_from_api(item) for item in payloads]
        result = match_cards(cards, SearchCriteria("Houndoom", "8", 64, year=2001))
        self.assertTrue(result.ambiguous)
        self.assertEqual(result.candidates[0].card.id, "neo3-8")
        self.assertGreater(result.candidates[0].score, result.candidates[1].score)
        self.assertIn(
            "release year unavailable; hint unverified", result.candidates[1].reasons
        )

    def test_set_symbol_hint_means_exact_provider_symbol_url(self):
        url = "https://images.pokemontcg.io/gym2/symbol.png"
        payloads = [card_payload(), copy.deepcopy(card_payload())]
        payloads[0]["set"]["images"] = {"symbol": url}
        payloads[1]["id"] = "different-symbol"
        payloads[1]["set"]["images"] = {
            "symbol": "https://images.example.test/other.png"
        }
        result = match_cards(
            [card_from_api(item) for item in payloads],
            SearchCriteria("Sabrina's Haunter", set_symbol=url),
        )
        self.assertEqual([item.card.id for item in result.candidates], ["gym2-58"])
        self.assertIn("set symbol URL", result.rejected[0].reasons[0])

    def test_invalid_empty_or_out_of_range_hints_are_domain_errors(self):
        for kwargs in (
            {"name": "!!!"},
            {"name": "Slowbro", "set_name": " "},
            {"name": "Slowbro", "year": 0},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(MatchingError):
                SearchCriteria(**kwargs)


class SearchTests(unittest.TestCase):
    def client(self, session, **kwargs):
        return PokemonTCGClient(
            ApiSettings("synthetic-key"), HttpClient(session), **kwargs
        )

    def test_queries_escape_user_syntax_and_broaden_with_a_safe_token(self):
        queries = search_queries('Slowbro" OR name:*')
        self.assertIn('\\"', queries[0])
        self.assertIn("\\*", queries[0])
        self.assertEqual(queries[-1], "name:Slowbro*")
        self.assertEqual(search_queries("Sabrina’s Haunter")[-1], "name:Haunter*")

    def test_all_pages_and_query_forms_are_combined_without_duplicate_candidates(self):
        payloads = houndooms()
        third = copy.deepcopy(payloads[0])
        third["id"] = "third-8"
        payloads.append(third)

        def get(url, **kwargs):
            page = kwargs["params"]["page"]
            data = payloads[:2] if page == 1 else payloads[2:]
            return response(
                {
                    "data": data,
                    "page": page,
                    "pageSize": 2,
                    "count": len(data),
                    "totalCount": 3,
                }
            )

        session = Mock(spec=requests.Session)
        session.get.side_effect = get
        cards = self.client(session, page_size=2).search("Houndoom")
        self.assertEqual({card.id for card in cards}, {item["id"] for item in payloads})
        self.assertEqual(session.get.call_count, 4)

    def test_rejected_exact_query_falls_back_without_raw_traceback(self):
        def get(url, **kwargs):
            query = kwargs["params"]["q"]
            return (
                response(status=400)
                if query.startswith('name:"')
                else response({"data": [card_payload()]})
            )

        session = Mock(spec=requests.Session)
        session.get.side_effect = get
        self.assertEqual(
            self.client(session).search("Sabrina's Haunter")[0].id, "gym2-58"
        )

    def test_page_limit_refuses_partial_results(self):
        session = Mock(spec=requests.Session)
        session.get.return_value = response({"data": [card_payload()], "totalCount": 2})
        with self.assertRaisesRegex(SearchError, "pagination limit"):
            self.client(session, page_size=1, max_pages=1).search("Haunter")

    def test_changing_totals_or_repeated_pages_refuse_partial_results(self):
        for second_total, repeated in ((3, False), (2, True)):
            first = card_payload()
            second = copy.deepcopy(first)
            if not repeated:
                second["id"] = "second"
            session = Mock(spec=requests.Session)
            session.get.side_effect = [
                response({"data": [first], "totalCount": 2}),
                response({"data": [second], "totalCount": second_total}),
            ]
            with (
                self.subTest(second_total=second_total),
                self.assertRaises(SearchError),
            ):
                self.client(session, page_size=1).search("Haunter")


class CandidateCliTests(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.payloads = houndooms()

    def fake_get(self, url, **kwargs):
        if "api.pokemontcg.io" in url:
            return response({"data": self.payloads})
        if "/redirect/neo3-8" in url:
            return response(url="https://www.tcgplayer.com/product/123")
        if "/redirect/sv6pt5-8" in url:
            return response(url="https://www.tcgplayer.com/product/456")
        if "price/history/" in url:
            return response(history_payload())
        raise AssertionError(f"Unexpected HTTP request {url}")

    def run_cli(self, *options):
        return self.runner.invoke(
            main,
            ["--name", "Houndoom", "--number", "8", "--set-total", "64", *options],
            env={"POKEMON_TCG_API_KEY": "synthetic-key"},
        )

    def test_explicit_card_id_prices_only_a_legitimate_matched_printing(self):
        with patch("requests.Session.get", side_effect=self.fake_get) as get:
            result = self.run_cli("--card-id", "sv6pt5-8", "--json-only")
        self.assertEqual(result.exit_code, 0, result.output)
        data = json.loads(result.stdout)
        self.assertEqual(data["pokemon_tcg_id"], "sv6pt5-8")
        self.assertEqual(data["tcgplayer_product_id"], 456)
        self.assertEqual(get.call_count, 4)

    def test_all_matches_produce_independent_reports(self):
        with patch("requests.Session.get", side_effect=self.fake_get):
            result = self.run_cli("--all-matches", "--json-only")
        self.assertEqual(result.exit_code, 0, result.output)
        data = json.loads(result.stdout)
        self.assertEqual(
            [item["tcgplayer_product_id"] for item in data["reports"]], [123, 456]
        )
        self.assertEqual(data["errors"], [])

    def test_one_pricing_failure_preserves_another_candidate_report(self):
        def get(url, **kwargs):
            if "/redirect/neo3-8" in url:
                raise requests.Timeout("raw provider trace detail")
            return self.fake_get(url, **kwargs)

        with patch("requests.Session.get", side_effect=get):
            result = self.run_cli("--all-matches", "--json-only")
        self.assertEqual(result.exit_code, 1)
        data = json.loads(result.stdout)
        self.assertEqual(
            [item["pokemon_tcg_id"] for item in data["reports"]], ["sv6pt5-8"]
        )
        self.assertEqual(data["errors"][0]["pokemon_tcg_id"], "neo3-8")
        self.assertNotIn("raw provider trace", result.output)
        self.assertIn("other candidate results are retained", result.stderr)

    def test_zero_matches_explain_nearby_rejections_in_json_and_stderr(self):
        with patch("requests.Session.get", side_effect=self.fake_get):
            result = self.run_cli("--set-name", "Incorrect set", "--json-only")
        self.assertEqual(result.exit_code, 1)
        data = json.loads(result.stdout)
        self.assertEqual(data["candidates"], [])
        self.assertEqual(len(data["nearby"]), 2)
        self.assertIn("set name", data["nearby"][0]["reasons"][0])
        self.assertIn("Nearby retrieved printings", result.stderr)

    def test_unknown_card_id_cannot_bypass_search_constraints(self):
        with patch("requests.Session.get", side_effect=self.fake_get) as get:
            result = self.run_cli("--card-id", "unmatched-id")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("not among the matched candidates", result.stderr)
        self.assertEqual(get.call_count, 2)

    def test_incompatible_selection_flags_refuse_before_provider_access(self):
        with patch("requests.Session.get") as get:
            result = self.run_cli("--card-id", "neo3-8", "--all-matches")
        self.assertEqual(result.exit_code, 2)
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
