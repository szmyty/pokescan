"""Click-only terminal styling; the reusable core and text renderer stay pure."""

from collections import defaultdict

import click

from .models import ConditionPrice, PokemonCardPriceReport


def print_price_summary(report: PokemonCardPriceReport) -> None:
    """Preserve the prototype's grouped, colored compact terminal report."""
    grouped: dict[str, list[ConditionPrice]] = defaultdict(list)
    for price in report.condition_prices:
        grouped[price.variant].append(price)

    click.echo()
    click.secho(report.name, fg="cyan", bold=True)
    click.echo(f"{report.set_name} {report.number}/{report.printed_total or '?'}")
    click.echo()
    if not grouped:
        click.echo("TCGplayer condition prices: N/A")
    for variant in sorted(grouped):
        click.secho(variant, fg="magenta", bold=True)
        for row in sorted(grouped[variant], key=lambda price: price.condition):
            click.echo(f"  {row.condition:20}", nl=False)
            if row.market_price is None:
                click.echo("N/A")
                continue
            color = (
                "green"
                if row.market_price >= 25
                else "yellow"
                if row.market_price >= 10
                else "red"
            )
            click.secho(f"${row.market_price:.2f}", fg=color, bold=True)
        click.echo()
