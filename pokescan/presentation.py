"""Pure text/JSON projections; rendering never fetches or mutates provider data."""

from __future__ import annotations

import json

from .models import MatchResult, PokemonCardPriceReport


def report_json(report: PokemonCardPriceReport) -> str:
    return json.dumps(report.to_dict(), indent=2, sort_keys=True)


def candidates_json(result: MatchResult) -> str:
    return json.dumps(
        {
            "ambiguous": result.ambiguous,
            "candidates": [
                {
                    "pokemon_tcg_id": item.card.id,
                    "name": item.card.name,
                    "number": item.card.number,
                    "printed_total": item.card.set.printed_total,
                    "total": item.card.set.total,
                    "set_name": item.card.set.name,
                    "reasons": list(item.reasons),
                }
                for item in result.candidates
            ],
            "diagnostics": list(result.diagnostics),
        },
        indent=2,
        sort_keys=True,
    )


def candidates_summary(result: MatchResult) -> str:
    rows = ["Multiple matching printings; refine the card number or printed set total."]
    for candidate in result.candidates:
        card = candidate.card
        rows.append(
            f"{card.id}: {card.name} — {card.set.name} "
            f"{card.number}/{card.set.printed_total or '?'}"
        )
    return "\n".join(rows)


def price_summary(report: PokemonCardPriceReport) -> str:
    rows = [
        report.name,
        f"{report.set_name} {report.number}/{report.printed_total or '?'}",
        "",
    ]
    if not report.condition_prices:
        rows.append("TCGplayer condition prices: N/A")
    for item in sorted(report.condition_prices, key=lambda p: (p.variant, p.condition)):
        value = f"${item.market_price:.2f}" if item.market_price is not None else "N/A"
        rows.append(f"{item.variant:20} {item.condition:20} {value}")
    return "\n".join(rows)


def human_summary(report: PokemonCardPriceReport) -> str:
    rows = [
        price_summary(report),
        "",
        f"Pokémon TCG ID: {report.pokemon_tcg_id}",
        f"TCGplayer Product ID: {report.tcgplayer_product_id}",
        f"Rarity: {report.rarity or 'N/A'}",
        f"Release Date: {report.release_date or 'N/A'}",
        f"Printed total: {report.printed_total}; API total: {report.total}",
        "Pokémon API Market Prices:",
    ]
    rows.extend(
        f"  {variant}: ${price:.2f}"
        for variant, price in sorted(report.pokemon_api_market_prices.items())
    )
    return "\n".join(rows)
