# Library boundaries

`pokescan.py` is a compatibility launcher. `pokescan.cli` is the Click adapter;
application code should import the package's typed core instead.

| Module | Responsibility |
| --- | --- |
| `models` | `Card`, `CardSet`, `CardVariant`, `CardCondition`, `SearchCriteria`, `CardCandidate`, `CardRejection`, `MatchResult`, `ConditionPrice`, `PokemonCardPriceReport`, `PricingBatch`, `PricingFailure`. |
| `config` | Explicit `ApiSettings`, including environment loading and credential-free representations. |
| `pokemon_api` | Card search and `card_from_api` provider normalization. |
| `matching` | Pure `match_cards(cards, criteria) -> MatchResult`. |
| `tcgplayer` | Product resolution and condition-price parsing/fetching. |
| `service` | `lookup_cards(criteria, client)`, independently callable `build_report(card, client)`, and `price_candidates(candidates, client)` retaining per-card outcomes. |
| `presentation` | Pure report/candidate JSON and text projections. |
| `cli_presentation` | Click-only grouped/color terminal display, imported only by the CLI. |
| `http` | Injectable HTTP transport, timeouts and provider failure conversion. |

`CardSet.printed_total` is the denominator physically printed on the card;
`CardSet.total` is the API's complete set count. They are not interchangeable.
Missing provider counts remain `None`. Candidates retain their card identity,
set metadata and match reasons. Multiple legitimate candidates are an ordinary
`MatchResult`, with `ambiguous=True`, rather than an exception. Building a report
for one candidate has no dependency on the other candidates.

Optional `SearchCriteria` fields are `set_name`, `set_symbol` (exact provider
symbol-image URL), `year` and `rarity`. Confirmed hints rank candidates; missing
optional metadata remains unverified and never silently resolves ambiguity.
`MatchResult.rejected` retains why other retrieved printings were excluded.
`price_candidates` returns `PricingBatch` with independently retained reports
and `PricingFailure` records. See [matching outcomes](MATCHING.md).

`PokemonCardPriceReport.to_dict()` preserves the prototype's JSON field names.
Providers can omit prices and product links: absence remains explicit and does
not become a guessed product or zero-dollar price. Unknown condition and variant
labels are retained rather than discarded.

All expected failures derive from `PokeScanError`:

| Exception | Meaning |
| --- | --- |
| `ConfigurationError` | Required API configuration is absent or empty. |
| `NetworkError` | Transport, timeout or non-search HTTP failure. |
| `SearchError` | The card provider rejects the available search query forms. |
| `MatchingError` | Invalid local search criteria. Zero or multiple candidates are data. |
| `ParsingError` | Invalid JSON or provider record shape. |
| `PricingError` | Unusable, negative or non-finite pricing value. |

The CLI converts these exceptions to concise Click errors; the core never
imports Click, writes output, exits the process or loads credentials implicitly.
`ApiSettings.from_environ()` is an explicit caller choice. HTTP clients are also
explicit: create `HttpClient(session)` with a fake session for offline use.

This refactor preserves the existing public provider endpoints and report
workflow. It does not establish upstream access-policy compliance, current live
availability, persistent inventory, a backend/mobile application or release
readiness; those remain their existing issue scopes.
