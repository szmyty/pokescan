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
uv run pokescan --name Slowbro --number 20 --set-total 122 --set-name BREAKpoint
uv run pokescan --name Houndoom --number 8 --set-total 64 --year 2001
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
or returns a JSON `candidates` result rather than aborting. Choose `--card-id ID`
from that result to price one printing, or `--all-matches` to price each
independently. A failure for one printing preserves the other reports, records
that card's error and returns a nonzero exit status.

```sh
uv run pokescan --name Houndoom --number 8 --set-total 64 --json-only
uv run pokescan --name Houndoom --number 8 --set-total 64 --card-id neo3-8 --json-only
uv run pokescan --name Houndoom --number 8 --set-total 64 --all-matches --json-only
```

Matching normalizes case, accents, punctuation, spaces and zero-padded numeric
runs, including promo/subset identifiers such as `SM210` and `TG01`. Gender
signs and stars remain significant: `Nidoran♀` never becomes `Nidoran♂`, and
`Crobat ★` does not become `Crobat`. A quoted search plus a broader safe name
token retrieves candidate records; all returned pages are exhausted and card IDs
are deduplicated before local matching. Search syntax, page bounds and changing
or inconsistent pagination produce clean errors instead of partial success.

Optional `--set-name`, `--year`, `--rarity` and `--set-symbol` hints can exclude
known mismatches. `--set-symbol` specifically means an **exact provider set-symbol
image URL**, not recognition of a physical symbol or a set-name/code alias.
Unknown optional metadata stays a lower-ranked, explicitly unverified candidate;
a higher rank never silently chooses a card. An unknown printed denominator
cannot satisfy `--set-total` by substituting API `total`.

Match results explain accepted and rejected criteria. Zero matches return an
actionable error and up to five nearby retrieved printings; `--json-only` also
emits a structured empty result with `nearby` reasons. `--verbose` writes all
retrieved-candidate diagnostics to stderr. See [matching and pricing outcomes](docs/MATCHING.md).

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
uv sync --locked
uv run --locked pytest --cov=pokescan --cov-fail-under=90
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy pokescan
uv build --no-build-isolation
```

CI runs the same checks on pushes and pull requests. The provider fixtures are synthetic. No test contacts the card or pricing services. The tests cover the full CLI
pipeline through injected responses, import independence, Unicode/promo matching,
hints and uncertainty, complete pagination, ambiguity and independent partial
pricing, JSON compatibility, missing/zero prices and typed provider failures.
Live provider compatibility and current prices require a separately authorized lookup.
