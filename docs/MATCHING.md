# Card identification and pricing outcomes

The matcher identifies a printing from observable metadata. It does not infer a
physical card's condition, grade, authenticity or market value from its name.
The known-case fixtures cover Sabrina's Haunter58/132, BREAKpoint Slowbro20/122
and two distinct Houndoom8/64 printings; fixture prices are synthetic, not live
provider observations.

## Retrieval and exact requirements

The Pokémon adapter escapes quoted user input, adds a safe broader name-token
query and exhausts every accepted query's pages. Provider card IDs deduplicate
overlapping queries. Pagination defaults to250 records/page and a maximum100
pages/query. Exhausting that bound, changing counts, repeated pages or rejected
continuation pages raises an explicit error rather than returning partial
results as complete. A rejected initial syntax form can fall back to another
form. Provider outages and malformed JSON remain typed failures with concise
CLI errors.

Local matching unifies case, accents, punctuation and spacing. Gender signs and
semantic stars/symbols remain distinct. Numbers retain promo/subset prefixes
and normalize case and numeric zero padding: `SM210` matches `sm0210`, and
`TG01` matches `tg1`; `TG01` does not match `GG01`.

Name, supplied card number and supplied printed denominator are exact normalized
requirements. `printedTotal` is the denominator on the physical card; API `total`
may include additional cards and is never an alternative denominator. Missing
`printedTotal` cannot confirm a supplied denominator.

## Optional hints and uncertainty

| Hint | Meaning |
| --- | --- |
| `--set-name` | Normalized provider set name, e.g. `BREAKpoint`. |
| `--set-symbol` | Exact provider symbol-image URL from `set.images.symbol`. No visual recognition or set-code alias is implied. |
| `--year` | Year from a valid provider release date. Missing/malformed dates remain unknown. |
| `--rarity` | Normalized provider rarity label. |

A known hint mismatch excludes the printing. Missing optional metadata remains
a legitimate, explicitly unverified candidate. Each confirmed criterion adds
one ranking point; the score is not a probability, and the highest score never
selects a candidate automatically. Equal scores use card ID for stable order.
All legitimate candidates remain available when ambiguity persists.

Accepted candidates carry confirming and unverified reasons. Rejected printings
carry explicit mismatches. Zero matches provide up to five nearby retrieved
printings ranked for diagnostic usefulness; these are not accepted matches or
invented external results. No returned cards still yields an actionable
name/number/hint diagnostic. Verbose diagnostics go to stderr.

## CLI outcomes

| Selection/outcome | Standard output | Exit status |
| --- | --- | --- |
| Unique match or `--card-id` selecting a matched printing | Existing single report JSON with `--json-only`; styled compact report otherwise. |0 on successful pricing. |
| Ambiguous, no explicit pricing selection | All candidate metadata/reasons; JSON has `ambiguous`, `candidates`, `diagnostics`, `nearby`. No price requests. |0. |
| No matches | `--json-only` emits an empty candidate result and nearby reasons; actionable explanation on stderr. |1. |
| `--all-matches` | JSON has `reports` and `errors`, with each printing priced independently; human mode shows successful reports and per-card failures. |0 when all succeed;1 on any per-card failure. |
| Unmatched `--card-id` | Concise selection error; does not bypass matching constraints. |1. |
| Both `--card-id` and `--all-matches` | Usage error before provider access. |2. |

One failed printing never discards another's successful report. An unresolved
provider product link preserves the existing report behavior: no guessed
product ID or condition prices. Current live provider access, response semantics
and prices are not established by offline fixtures; broader product-resolution,
pricing-history and provider-compliance work remain their existing scopes.
