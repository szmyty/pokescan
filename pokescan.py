#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from dataclasses import dataclass
from typing import Any
from collections import defaultdict

import click
import requests

POKEMON_TCG_API_URL = "https://api.pokemontcg.io/v2/cards"
TCGPLAYER_PRICE_HISTORY_URL = "https://infinite-api.tcgplayer.com/price/history/{product_id}/detailed"


@dataclass
class ConditionPrice:
    variant: str
    condition: str
    market_price: float | None
    low_sale_price: float | None
    high_sale_price: float | None
    quantity_sold: int | None
    transaction_count: int | None
    bucket_start_date: str | None
    sku_id: str | None


@dataclass
class PokemonCardPriceReport:
    pokemon_tcg_id: str
    tcgplayer_product_id: int | None
    name: str
    set_name: str
    number: str
    printed_total: int
    total: int
    rarity: str | None
    release_date: str | None
    pokemon_tcg_url: str | None
    tcgplayer_redirect_url: str | None
    pokemon_api_market_prices: dict[str, float]
    condition_prices: list[ConditionPrice]


def log(message: str, verbose: bool) -> None:
    """Print a verbose log message."""

    if verbose:
        click.echo(f"[debug] {message}", err=True)


def get_api_key() -> str:
    """Get the Pokemon TCG API key."""

    api_key = os.environ.get("POKEMON_TCG_API_KEY")

    if not api_key:
        raise click.ClickException(
            "Missing POKEMON_TCG_API_KEY environment variable."
        )

    return api_key


def search_cards(
    name: str,
    verbose: bool,
) -> list[dict[str, Any]]:
    """Search for cards."""

    queries = [
        f'name:"{name}"',
        f"name:{name}",
        f'name:"{name.split("'")[0]}"',
    ]

    last_error = None

    for query in queries:
        try:
            log(f"Trying query: {query}", verbose)

            response = requests.get(
                POKEMON_TCG_API_URL,
                params={"q": query},
                headers={
                    "X-Api-Key": get_api_key(),
                },
                timeout=30,
            )

            response.raise_for_status()

            return response.json()["data"]

        except requests.exceptions.HTTPError as error:
            last_error = error

    raise click.ClickException(
        f"Unable to search card: {name}"
    ) from last_error

def filter_cards(
    cards: list[dict[str, Any]],
    name: str,
    number: int | None,
    set_total: int | None,
    verbose: bool,
) -> list[dict[str, Any]]:
    """Filter cards locally."""

    exact_name_cards = [
        card
        for card in cards
        if card["name"].lower() == name.lower()
    ]

    log(f"Exact name matches: {len(exact_name_cards)}", verbose)

    cards = exact_name_cards

    if number is not None:
        cards = [
            card
            for card in cards
            if card["number"] == str(number)
        ]

        log(f"After number filter ({number}): {len(cards)}", verbose)

    if set_total is not None:
        cards = [
            card
            for card in cards
            if (
                card["set"].get("printedTotal") == set_total
                or card["set"].get("total") == set_total
            )
        ]

        log(f"After set total filter ({set_total}): {len(cards)}", verbose)

    return cards


def get_pokemon_api_market_prices(
    card: dict[str, Any],
) -> dict[str, float]:
    """Return all Pokemon API market prices."""

    tcgplayer = card.get("tcgplayer", {})
    results: dict[str, float] = {}

    for variant_name, variant_data in tcgplayer.get("prices", {}).items():
        market = variant_data.get("market")

        if market is not None:
            results[variant_name] = float(market)

    return results


def resolve_tcgplayer_product_id(
    card: dict[str, Any],
    verbose: bool,
) -> tuple[int | None, str | None]:
    """Follow the Pokemon API TCGplayer URL and extract the product ID."""

    tcgplayer_url = card.get("tcgplayer", {}).get("url")

    if not tcgplayer_url:
        log("No TCGplayer URL on card.", verbose)
        return None, None

    log(f"Following TCGplayer redirect: {tcgplayer_url}", verbose)

    response = requests.get(
        tcgplayer_url,
        allow_redirects=True,
        timeout=30,
    )

    log(f"Redirect status: {response.status_code}", verbose)
    log(f"Final TCGplayer URL: {response.url}", verbose)

    response.raise_for_status()

    match = re.search(
        r"/product/(\d+)",
        response.url,
    )

    if not match:
        log("Could not extract product ID from final URL.", verbose)
        return None, response.url

    product_id = int(match.group(1))

    log(f"Extracted TCGplayer product ID: {product_id}", verbose)

    return product_id, response.url


def parse_float(
    value: Any,
) -> float | None:
    """Parse a float-like value."""

    if value in (None, "", "0"):
        return None

    return float(value)


def parse_int(
    value: Any,
) -> int | None:
    """Parse an int-like value."""

    if value in (None, ""):
        return None

    return int(value)


def fetch_condition_prices(
    product_id: int,
    verbose: bool,
) -> list[ConditionPrice]:
    """Fetch condition-specific TCGplayer price history."""

    url = TCGPLAYER_PRICE_HISTORY_URL.format(
        product_id=product_id,
    )

    log(f"Fetching condition prices: {url}", verbose)

    response = requests.get(
        url,
        params={
            "range": "quarter",
        },
        headers={
            "Accept": "application/json",
            "Origin": "https://www.tcgplayer.com",
            "Referer": "https://www.tcgplayer.com/",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/148.0.0.0 Safari/537.36"
            ),
        },
        timeout=30,
    )

    log(f"Condition price URL: {response.url}", verbose)
    log(f"Condition price status: {response.status_code}", verbose)

    response.raise_for_status()

    payload = response.json()
    rows = payload.get("result", [])

    log(f"Condition price rows: {len(rows)}", verbose)

    condition_prices: list[ConditionPrice] = []

    for row in rows:
        buckets = row.get("buckets", [])

        if buckets:
            latest_bucket = buckets[0]
        else:
            latest_bucket = {}

        condition_prices.append(
            ConditionPrice(
                variant=row.get("variant"),
                condition=row.get("condition"),
                market_price=parse_float(
                    latest_bucket.get("marketPrice"),
                ),
                low_sale_price=parse_float(
                    latest_bucket.get("lowSalePrice"),
                ),
                high_sale_price=parse_float(
                    latest_bucket.get("highSalePrice"),
                ),
                quantity_sold=parse_int(
                    latest_bucket.get("quantitySold"),
                ),
                transaction_count=parse_int(
                    latest_bucket.get("transactionCount"),
                ),
                bucket_start_date=latest_bucket.get("bucketStartDate"),
                sku_id=row.get("skuId"),
            )
        )

    return condition_prices


def build_report(
    card: dict[str, Any],
    verbose: bool,
) -> PokemonCardPriceReport:
    """Build a full card price report."""

    product_id, redirect_url = resolve_tcgplayer_product_id(
        card=card,
        verbose=verbose,
    )

    condition_prices: list[ConditionPrice] = []

    if product_id is not None:
        condition_prices = fetch_condition_prices(
            product_id=product_id,
            verbose=verbose,
        )

    return PokemonCardPriceReport(
        pokemon_tcg_id=card["id"],
        tcgplayer_product_id=product_id,
        name=card["name"],
        set_name=card["set"]["name"],
        number=card["number"],
        printed_total=card["set"]["printedTotal"],
        total=card["set"]["total"],
        rarity=card.get("rarity"),
        release_date=card["set"].get("releaseDate"),
        pokemon_tcg_url=card.get("tcgplayer", {}).get("url"),
        tcgplayer_redirect_url=redirect_url,
        pokemon_api_market_prices=get_pokemon_api_market_prices(card),
        condition_prices=condition_prices,
    )

from collections import defaultdict


def print_price_summary(
    report: PokemonCardPriceReport,
) -> None:
    """Print a compact pricing summary."""

    grouped = defaultdict(list)

    for price in report.condition_prices:
        grouped[price.variant].append(price)

    click.echo()
    click.secho(
        f"{report.name}",
        fg="cyan",
        bold=True,
    )

    click.echo(
        f"{report.set_name} "
        f"{report.number}/{report.printed_total}"
    )

    click.echo()

    for variant in sorted(grouped):
        click.secho(
            variant,
            fg="magenta",
            bold=True,
        )

        rows = sorted(
            grouped[variant],
            key=lambda item: item.condition,
        )

        for row in rows:
            market_price = row.market_price or 0

            if market_price >= 25:
                color = "green"
            elif market_price >= 10:
                color = "yellow"
            else:
                color = "red"

            click.echo(
                f"  {row.condition:20}",
                nl=False,
            )

            click.secho(
                f"${market_price:.2f}",
                fg=color,
                bold=True,
            )

        click.echo()


def print_human_summary(
    report: PokemonCardPriceReport,
) -> None:
    """Print a readable summary."""

    click.echo("=" * 80)
    click.echo(f"{report.name}")
    click.echo("=" * 80)
    click.echo(f"Pokemon TCG ID: {report.pokemon_tcg_id}")
    click.echo(f"TCGplayer Product ID: {report.tcgplayer_product_id}")
    click.echo(f"Set: {report.set_name}")
    click.echo(f"Number: {report.number}/{report.printed_total}")
    click.echo(f"Rarity: {report.rarity}")
    click.echo(f"Release Date: {report.release_date}")

    click.echo()
    click.echo("Pokemon API Market Prices")

    if report.pokemon_api_market_prices:
        for variant, price in sorted(
            report.pokemon_api_market_prices.items()
        ):
            click.echo(f"  {variant:25} ${price:.2f}")
    else:
        click.echo("  N/A")

    click.echo()
    click.echo("TCGplayer Condition Prices")

    if report.condition_prices:
        for price in sorted(
            report.condition_prices,
            key=lambda item: (
                item.variant or "",
                item.condition or "",
            ),
        ):
            value = (
                f"${price.market_price:.2f}"
                if price.market_price is not None
                else "N/A"
            )

            click.echo(
                f"  {price.variant:15} "
                f"{price.condition:20} "
                f"{value:>8} "
                f"as of {price.bucket_start_date}"
            )
    else:
        click.echo("  N/A")


@click.command()
@click.option(
    "--name",
    required=True,
    help="Exact card name.",
)
@click.option(
    "--number",
    type=int,
    help="Card number, e.g. 58.",
)
@click.option(
    "--set-total",
    type=int,
    help="Set total, e.g. 132 from 58/132.",
)
@click.option(
    "--verbose",
    is_flag=True,
    help="Print debug logs.",
)
@click.option(
    "--json-only",
    is_flag=True,
    help="Only print the final JSON report.",
)
def main(
    name: str,
    number: int | None,
    set_total: int | None,
    verbose: bool,
    json_only: bool,
) -> None:
    """Build a Pokemon card pricing report."""

    cards = search_cards(
        name=name,
        verbose=verbose,
    )

    cards = filter_cards(
        cards=cards,
        name=name,
        number=number,
        set_total=set_total,
        verbose=verbose,
    )

    if not cards:
        raise click.ClickException(
            "No matching cards found."
        )

    if len(cards) > 1:
        click.echo()
        click.echo("Multiple Matches")
        click.echo("=" * 80)

        for card in cards:
            click.echo(
                f"{card['id']:20} "
                f"{card['name']:25} "
                f"{card['number']:10} "
                f"{card['set']['printedTotal']:10} "
                f"{card['set']['name']}"
            )

        raise click.ClickException(
            "Multiple matching cards found."
        )

    report = build_report(
        card=cards[0],
        verbose=verbose,
    )

    if json_only:
        click.echo(
            json.dumps(
                asdict(report),
                indent=2,
                sort_keys=True,
            )
        )
        return

    if verbose:
        print_human_summary(report)

        click.echo()
        click.echo("Final JSON")
        click.echo("=" * 80)

        click.echo(
            json.dumps(
                asdict(report),
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print_price_summary(report)

if __name__ == "__main__":
    main()