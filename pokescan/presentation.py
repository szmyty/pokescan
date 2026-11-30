"""Pure text/JSON projections; rendering never fetches or mutates provider data."""

from __future__ import annotations

import json

from .models import Card, MatchResult, PokemonCardPriceReport, PricingBatch


def report_json(report: PokemonCardPriceReport) -> str:
    return json.dumps(report.to_dict(), indent=2, sort_keys=True)


def candidates_json(result: MatchResult) -> str:
    return json.dumps(
        {
            "ambiguous": result.ambiguous,
            "candidates": [
                {
                    **_candidate_fields(item.card),
                    "reasons": list(item.reasons),
                    "score": item.score,
                }
                for item in result.candidates
            ],
            "diagnostics": list(result.diagnostics),
            "nearby": [
                {**_candidate_fields(item.card), "reasons": list(item.reasons)}
                for item in result.rejected[:5]
            ],
        },
        indent=2,
        sort_keys=True,
    )


def candidates_summary(result: MatchResult) -> str:
    rows = [
        "Multiple matching printings. Use --card-id ID to price one, "
        "--all-matches to price each, or add set/year hints."
    ]
    for candidate in result.candidates:
        card = candidate.card
        rows.append(
            f"{card.id}: {card.name} — {card.set.name} "
            f"{card.number}/{card.set.printed_total or '?'}"
        )
        rows.append("  " + "; ".join(candidate.reasons))
    return "\n".join(rows)


def _candidate_fields(card: Card) -> dict:
    return {
        "pokemon_tcg_id": card.id,
        "name": card.name,
        "number": card.number,
        "printed_total": card.set.printed_total,
        "total": card.set.total,
        "set_id": card.set.id,
        "set_name": card.set.name,
        "set_symbol_url": card.set.symbol_url,
        "release_date": card.set.release_date,
        "rarity": card.rarity,
    }


def no_matches_summary(result: MatchResult) -> str:
    rows = [
        "No matching cards found. Check the full card name, printed number and "
        "printed denominator; try removing a set/year hint."
    ]
    if result.rejected:
        rows.append("Nearby retrieved printings (not accepted matches):")
        for item in result.rejected[:5]:
            card = item.card
            rows.append(
                f"  {card.id}: {card.name}, "
                f"{card.number}/{card.set.printed_total or '?'} "
                f"in {card.set.name}: {'; '.join(item.reasons)}"
            )
    return "\n".join(rows)


def pricing_batch_json(batch: PricingBatch) -> str:
    return json.dumps(
        {
            "reports": [report.to_dict() for report in batch.reports],
            "errors": [
                {"pokemon_tcg_id": failure.card_id, "message": failure.message}
                for failure in batch.failures
            ],
        },
        indent=2,
        sort_keys=True,
    )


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
