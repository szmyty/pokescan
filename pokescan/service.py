"""Reusable search/match/report use cases; no CLI input or output."""

from __future__ import annotations

from collections.abc import Iterable

from .errors import PokeScanError
from .matching import match_cards
from .models import (
    Card,
    CardCandidate,
    MatchResult,
    PokemonCardPriceReport,
    PricingBatch,
    PricingFailure,
    SearchCriteria,
)
from .pokemon_api import PokemonTCGClient
from .tcgplayer import TCGplayerClient


def lookup_cards(criteria: SearchCriteria, client: PokemonTCGClient) -> MatchResult:
    """Return matching card data, including legitimate ambiguous printings."""
    return match_cards(client.search(criteria.name), criteria)


def build_report(card: Card, client: TCGplayerClient) -> PokemonCardPriceReport:
    """Price one selected printing independently of all other candidates."""
    product_id, redirect_url = client.resolve_product(card)
    condition_prices = (
        client.fetch_condition_prices(product_id) if product_id is not None else []
    )
    return PokemonCardPriceReport(
        pokemon_tcg_id=card.id,
        tcgplayer_product_id=product_id,
        name=card.name,
        set_name=card.set.name,
        number=card.number,
        printed_total=card.set.printed_total,
        total=card.set.total,
        rarity=card.rarity,
        release_date=card.set.release_date,
        pokemon_tcg_url=card.tcgplayer_url,
        tcgplayer_redirect_url=redirect_url,
        pokemon_api_market_prices={
            item.name: item.market_price
            for item in card.variants
            if item.market_price is not None
        },
        condition_prices=condition_prices,
    )


def price_candidates(
    candidates: Iterable[CardCandidate], client: TCGplayerClient
) -> PricingBatch:
    """Price every requested printing independently, retaining partial outcomes."""
    reports = []
    failures = []
    for candidate in candidates:
        try:
            reports.append(build_report(candidate.card, client))
        except PokeScanError as error:
            failures.append(PricingFailure(candidate.card.id, str(error)))
    return PricingBatch(tuple(reports), tuple(failures))
