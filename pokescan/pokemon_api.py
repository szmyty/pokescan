"""Pokémon TCG API search and provider-to-domain normalization."""

from __future__ import annotations

import math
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
    ) -> None:
        self.settings = settings
        self.http = http if http is not None else HttpClient()
        self.log = logger if logger is not None else lambda _: None

    def search(self, name: str) -> tuple[Card, ...]:
        """Fetch cards for a name; local matching remains a separate operation."""
        queries = (f'name:"{name}"', f"name:{name}")
        for query in queries:
            self.log(f"Trying card query: {query}")
            response = self.http.get(
                POKEMON_TCG_API_URL,
                purpose="Pokémon TCG search",
                params={"q": query},
                headers={"X-Api-Key": self.settings.pokemon_tcg_api_key},
            )
            if response.status_code in (400, 422):
                continue
            self.http.require_success(response, purpose="Pokémon TCG search")
            payload = self.http.json(response, purpose="Pokémon TCG search")
            if not isinstance(payload, Mapping) or not isinstance(
                payload.get("data"), list
            ):
                raise ParsingError("Pokémon TCG search returned an invalid card list.")
            if not all(isinstance(item, Mapping) for item in payload["data"]):
                raise ParsingError("Pokémon TCG search returned an invalid card list.")
            return tuple(card_from_api(item) for item in payload["data"])
        raise SearchError("Pokémon TCG could not execute the card-name query.")
