"""Pokémon TCG API search and provider-to-domain normalization."""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Callable, Mapping
from typing import Any

from .config import ApiSettings
from .errors import ParsingError, SearchError
from .http import HttpClient
from .models import Card, CardSet, CardVariant

POKEMON_TCG_API_URL = "https://api.pokemontcg.io/v2/cards"


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ParsingError("Pokémon TCG returned an invalid set count.")
    return value


def _optional_text(value: Any) -> str | None:
    if value is not None and not isinstance(value, str):
        raise ParsingError("Pokémon TCG returned invalid optional card metadata.")
    return value


def card_from_api(value: Mapping[str, Any]) -> Card:
    """Normalize a provider card while preserving printedTotal and total."""
    try:
        card_id, name, number = value["id"], value["name"], value["number"]
        set_data = value["set"]
        if not all(isinstance(v, str) and v for v in (card_id, name, number)):
            raise ValueError
        if not isinstance(set_data, Mapping) or not isinstance(set_data["name"], str):
            raise ValueError
        tcgplayer = value.get("tcgplayer") or {}
        if not isinstance(tcgplayer, Mapping):
            raise ValueError
        prices = tcgplayer.get("prices") or {}
        if not isinstance(prices, Mapping):
            raise ValueError
        variants = []
        for variant, details in prices.items():
            if not isinstance(details, Mapping):
                raise ValueError
            market = details.get("market")
            if market is not None:
                market = float(market)
                if not math.isfinite(market) or market < 0:
                    raise ValueError
            variants.append(CardVariant(str(variant), market))
        images = set_data.get("images") or {}
        if not isinstance(images, Mapping):
            raise ValueError
        return Card(
            id=card_id,
            name=name,
            number=number,
            set=CardSet(
                id=str(set_data.get("id", "")),
                name=set_data["name"],
                printed_total=_optional_int(set_data.get("printedTotal")),
                total=_optional_int(set_data.get("total")),
                release_date=_optional_text(set_data.get("releaseDate")),
                symbol_url=_optional_text(images.get("symbol")),
            ),
            rarity=_optional_text(value.get("rarity")),
            tcgplayer_url=_optional_text(tcgplayer.get("url")),
            variants=tuple(variants),
        )
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise ParsingError("Pokémon TCG returned an invalid card record.") from error


class PokemonTCGClient:
    def __init__(
        self,
        settings: ApiSettings,
        http: HttpClient | None = None,
        logger: Callable[[str], None] | None = None,
        *,
        page_size: int = 250,
        max_pages: int = 100,
    ) -> None:
        if not 1 <= page_size <= 250 or max_pages < 1:
            raise SearchError("Invalid card-search pagination limits.")
        self.settings = settings
        self.http = http if http is not None else HttpClient()
        self.log = logger if logger is not None else lambda _: None
        self.page_size = page_size
        self.max_pages = max_pages

    def search(self, name: str) -> tuple[Card, ...]:
        """Combine exact and broader name searches, paging and deduplicating IDs.

        Every accepted query is exhausted. Bounds or inconsistent pagination fail
        explicitly rather than silently claiming that a truncated list is complete.
        """
        cards = {}
        successful_queries = 0
        for query in search_queries(name):
            self.log(f"Trying card query: {query}")
            found = self._search_query(query)
            if found is None:
                self.log("The provider rejected this query form; trying another form.")
                continue
            successful_queries += 1
            for card in found:
                cards.setdefault(card.id, card)
        if not successful_queries:
            raise SearchError(
                "Pokémon TCG rejected the card-name searches. Try a simpler card name."
            )
        return tuple(cards.values())

    def _search_query(self, query: str) -> tuple[Card, ...] | None:
        cards: dict[str, Card] = {}
        expected_total = None
        for page in range(1, self.max_pages + 1):
            response = self.http.get(
                POKEMON_TCG_API_URL,
                purpose="Pokémon TCG search",
                params={"q": query, "page": page, "pageSize": self.page_size},
                headers={"X-Api-Key": self.settings.pokemon_tcg_api_key},
            )
            if response.status_code in (400, 422):
                if page == 1:
                    return None
                raise SearchError(
                    "Pokémon TCG rejected a continuation page; results are incomplete."
                )
            self.http.require_success(response, purpose="Pokémon TCG search")
            payload = self.http.json(response, purpose="Pokémon TCG search")
            if not isinstance(payload, Mapping) or not isinstance(
                payload.get("data"), list
            ):
                raise ParsingError("Pokémon TCG search returned an invalid card list.")
            if not all(isinstance(item, Mapping) for item in payload["data"]):
                raise ParsingError("Pokémon TCG search returned an invalid card list.")
            rows = payload["data"]
            for field, expected in (
                ("page", page),
                ("pageSize", self.page_size),
                ("count", len(rows)),
            ):
                if field in payload and (
                    isinstance(payload[field], bool) or payload[field] != expected
                ):
                    raise ParsingError(
                        "Pokémon TCG returned inconsistent pagination metadata."
                    )
            total = payload.get("totalCount")
            if total is not None:
                if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                    raise ParsingError("Pokémon TCG returned an invalid search total.")
                if expected_total is not None and total != expected_total:
                    raise SearchError(
                        "Pokémon TCG search changed during pagination; "
                        "retry the lookup."
                    )
                expected_total = total
            for item in rows:
                card = card_from_api(item)
                if card.id in cards:
                    raise SearchError(
                        "Pokémon TCG repeated a card during pagination; "
                        "results are incomplete."
                    )
                cards[card.id] = card
            if len(rows) > self.page_size or (
                expected_total is not None and len(cards) > expected_total
            ):
                raise ParsingError("Pokémon TCG returned inconsistent search counts.")
            if expected_total is not None:
                if len(cards) == expected_total:
                    return tuple(cards.values())
                if not rows:
                    raise SearchError(
                        "Pokémon TCG returned an empty continuation "
                        "before the search was complete."
                    )
            elif len(rows) < self.page_size:
                return tuple(cards.values())
        raise SearchError(
            "Card search exceeded its pagination limit; "
            "narrow the name rather than using partial results."
        )


def _quoted_name(value: str) -> str:
    escaped = re.sub(r'([+\-!():^\[\]"{}~*?|&/\\])', r"\\\1", value)
    return f'name:"{escaped}"'


def search_queries(name: str) -> tuple[str, ...]:
    """Escape user text and add a safe broad token for punctuation variations."""
    canonical = unicodedata.normalize("NFKC", name).translate(
        str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})
    )
    canonical = " ".join(canonical.split())
    tokens = re.findall(r"[^\W_]+", canonical, flags=re.UNICODE)
    meaningful = [
        word
        for word in tokens
        if word.casefold() not in {"s", "ex", "gx", "v", "vmax", "vstar"}
    ]
    if not meaningful:
        meaningful = tokens
    if not meaningful:
        raise SearchError("Card name must contain a searchable letter or number.")
    broad = max(enumerate(meaningful), key=lambda pair: (len(pair[1]), pair[0]))[1]
    queries = (_quoted_name(name.strip()), _quoted_name(canonical), f"name:{broad}*")
    return tuple(dict.fromkeys(queries))
