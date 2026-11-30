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
    report_json,
)
from .service import build_report, lookup_cards
from .tcgplayer import TCGplayerClient


@click.command()
@click.option("--name", required=True, help="Exact card name.")
@click.option("--number", type=str, help="Printed card number, e.g. 58 or SM210.")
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
    set_total: int | None,
    verbose: bool,
    json_only: bool,
) -> None:
    """Find a Pokémon card printing and its condition-price report."""

    def logger(message: str) -> None:
        if verbose:
            click.echo(f"[debug] {message}", err=True)

    try:
        settings = ApiSettings.from_environ()
        result = lookup_cards(
            SearchCriteria(name, number, set_total),
            PokemonTCGClient(settings, logger=logger),
        )
        for message in result.diagnostics:
            logger(message)
        if not result.candidates:
            raise click.ClickException(
                "No matching cards found. Refine the name or number."
            )
        if result.ambiguous:
            click.echo(
                candidates_json(result) if json_only else candidates_summary(result)
            )
            return
        report = build_report(result.candidates[0].card, TCGplayerClient(logger=logger))
        if json_only:
            click.echo(report_json(report))
        elif verbose:
            click.echo(human_summary(report))
            click.echo("\nFinal JSON\n" + report_json(report))
        else:
            print_price_summary(report)
    except PokeScanError as error:
        raise click.ClickException(str(error)) from error
