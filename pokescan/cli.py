"""Thin Click adapter over typed search, matching, and pricing services."""

from __future__ import annotations

import click

from .cli_presentation import print_price_summary
from .config import ApiSettings
from .errors import PokeScanError
from .models import SearchCriteria
from .pokemon_api import PokemonTCGClient
from .presentation import (
    candidates_json,
    candidates_summary,
    human_summary,
    no_matches_summary,
    pricing_batch_json,
    report_json,
)
from .service import build_report, lookup_cards, price_candidates
from .tcgplayer import TCGplayerClient


@click.command()
@click.option("--name", required=True, help="Exact card name.")
@click.option("--number", type=str, help="Printed card number, e.g. 58 or SM210.")
@click.option(
    "--set-name", help="Optional set-name hint; known mismatches are excluded."
)
@click.option(
    "--set-symbol",
    help="Optional exact provider set-symbol image URL, not a set name or ID.",
)
@click.option(
    "--year", type=click.IntRange(1, 9999), help="Optional release-year hint."
)
@click.option(
    "--rarity", help="Optional rarity hint; unknown metadata stays unverified."
)
@click.option("--card-id", help="Price one of the matched Pokémon TCG card IDs.")
@click.option(
    "--all-matches", is_flag=True, help="Price each matched printing independently."
)
@click.option(
    "--set-total",
    type=click.IntRange(min=1),
    help="Printed set total, e.g. 132 from 58/132.",
)
@click.option("--verbose", is_flag=True, help="Print diagnostics to stderr.")
@click.option("--json-only", is_flag=True, help="Only print the final JSON result.")
def main(
    name: str,
    number: str | None,
    set_name: str | None,
    set_symbol: str | None,
    year: int | None,
    rarity: str | None,
    card_id: str | None,
    all_matches: bool,
    set_total: int | None,
    verbose: bool,
    json_only: bool,
) -> None:
    """Find a Pokémon card printing and its condition-price report."""

    def logger(message: str) -> None:
        if verbose:
            click.echo(f"[debug] {message}", err=True)

    if card_id is not None and all_matches:
        raise click.UsageError("Choose either --card-id or --all-matches.")
    try:
        settings = ApiSettings.from_environ()
        result = lookup_cards(
            SearchCriteria(name, number, set_total, set_name, set_symbol, year, rarity),
            PokemonTCGClient(settings, logger=logger),
        )
        for message in result.diagnostics:
            logger(message)
        for item in result.candidates:
            logger(f"Accepted {item.card.id}: {'; '.join(item.reasons)}")
        for rejection in result.rejected:
            logger(f"Rejected {rejection.card.id}: {'; '.join(rejection.reasons)}")
        if not result.candidates:
            if json_only:
                click.echo(candidates_json(result))
            raise click.ClickException(no_matches_summary(result))
        selected = result.candidates
        if card_id is not None:
            selected = tuple(item for item in selected if item.card.id == card_id)
            if not selected:
                raise click.ClickException(
                    "Requested --card-id is not among the matched candidates; "
                    "list candidates first or adjust the search criteria."
                )
        if all_matches:
            batch = price_candidates(selected, TCGplayerClient(logger=logger))
            if json_only:
                click.echo(pricing_batch_json(batch))
            else:
                for report in batch.reports:
                    print_price_summary(report)
                for failure in batch.failures:
                    click.echo(f"{failure.card_id}: {failure.message}", err=True)
            if batch.failures:
                raise click.ClickException(
                    f"Pricing failed for {len(batch.failures)} candidate(s); "
                    "other candidate results are retained."
                )
            return
        if len(selected) > 1:
            click.echo(
                candidates_json(result) if json_only else candidates_summary(result)
            )
            return
        report = build_report(selected[0].card, TCGplayerClient(logger=logger))
        if json_only:
            click.echo(report_json(report))
        elif verbose:
            click.echo(human_summary(report))
            click.echo("\nFinal JSON\n" + report_json(report))
        else:
            print_price_summary(report)
    except PokeScanError as error:
        raise click.ClickException(str(error)) from error
