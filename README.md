# pokescan

🃏 Pokémon card lookup and condition-price reports, as a Python library and CLI.

Python 3.12 or newer is required. Install the locked environment with [uv](https://docs.astral.sh/uv/):

```sh
uv sync --locked
```

Set `POKEMON_TCG_API_KEY` in your environment before a real lookup. Do not commit
credentials. The command reads the existing Pokémon TCG and TCGplayer endpoints;
provider availability, access terms and current prices are external to this
package. Tests use synthetic HTTP responses and need no key or provider access.

```sh
uv run pokescan --name "Sabrina's Haunter" --number 58 --set-total 132
uv run pokescan --name "Sabrina's Haunter" --number 58 --set-total 132 --json-only
```

`uv run python pokescan.py ...` remains a compatibility entry point;
`uv run python -m pokescan ...` uses the same CLI. `--verbose` writes diagnostics
to stderr and includes detailed report output. `--json-only` keeps stdout valid
JSON, including when diagnostics are enabled.

The denominator in `58/132` is `printed_total`, from the API's `printedTotal`.
The API's possibly larger `total` remains a separate report field. Missing
prices display as `N/A`; zero prices remain zero. Numeric and alphanumeric
printed numbers are represented as strings.

A unique match follows the existing lookup → product redirect → condition-price
workflow and keeps the original JSON report field names. Ambiguous searches
return all matching printings as data, with exit status zero; the CLI lists them
or returns a JSON `candidates` result rather than aborting. Refine the number or
printed total to select a printing. Each candidate can also be passed to
`build_report` independently by a library client.

## Reusable core

```python
from pokescan import ApiSettings, SearchCriteria, lookup_cards, build_report
from pokescan.pokemon_api import PokemonTCGClient
from pokescan.tcgplayer import TCGplayerClient

matches = lookup_cards(
    SearchCriteria("Sabrina's Haunter", number="58", printed_total=132),
    PokemonTCGClient(ApiSettings.from_environ()),
)
for candidate in matches.candidates:
    report = build_report(candidate.card, TCGplayerClient())
    print(report.to_dict())
```

The library imports without Click and does no I/O at import time. Clients accept
an injectable `HttpClient`/`requests.Session`; callers own provider credentials
and decide which candidates to price. Public data types are immutable
dataclasses for cards, sets, variants, candidates, match results, condition
prices and reports. Standard conditions use `CardCondition`; unrecognized
provider labels remain intact. See [the package interfaces](docs/API.md).

## Development

Run the offline tests after installing the locked dependencies:

```sh
uv run --locked python -m unittest discover -s tests -v
```

No test contacts the card or pricing services. The tests cover the full CLI
pipeline through injected responses, import independence, ambiguity, JSON
compatibility, missing/zero prices and typed provider failures. Live provider
compatibility and current prices require a separately authorized lookup.
