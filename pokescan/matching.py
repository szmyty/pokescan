"""Pure matching over observable card metadata, with explicit uncertainty."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from datetime import date
from difflib import SequenceMatcher

from .models import Card, CardCandidate, CardRejection, MatchResult, SearchCriteria


def normalize_name(value: str) -> str:
    """Unify case, diacritics, punctuation and spaces; retain semantic symbols.

    Gender signs, stars and other symbols remain distinct: Nidoran♀ is never
    Nidoran♂, and a star printing is not silently folded into an ordinary name.
    """
    value = unicodedata.normalize("NFKD", value).casefold()
    value = value.translate(str.maketrans({"ʼ": None}))
    return "".join(
        character
        for character in value
        if unicodedata.category(character)[0] in ("L", "N", "S")
    )


def normalize_number(value: str) -> str:
    """Preserve promo/subset prefixes while comparing numeric runs sans padding."""
    value = "".join(unicodedata.normalize("NFKC", value).split()).casefold()
    return re.sub(r"[0-9]+", lambda part: part.group().lstrip("0") or "0", value)


def _release_year(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.replace("/", "-")).year
    except ValueError:
        return None


def match_cards(cards: Iterable[Card], criteria: SearchCriteria) -> MatchResult:
    """Filter known mismatches, retain unknown optional hints, rank confirmations.

    Name, number and printed denominator are exact normalized requirements.
    Optional hints reject a known mismatch; missing hint metadata remains a
    lower-ranked legitimate candidate with an explicit unverified reason.
    Scores count confirmed criteria; they are not probabilities or auto-selection.
    """
    unique = {card.id: card for card in cards}
    candidates = []
    rejected = []
    wanted_name = normalize_name(criteria.name)
    for card in unique.values():
        reasons = []
        failures = []
        score = 0
        if normalize_name(card.name) == wanted_name:
            reasons.append("normalized exact name")
            score += 1
        else:
            failures.append(f"name differs: {card.name}")
        if criteria.number is not None:
            if normalize_number(card.number) == normalize_number(criteria.number):
                reasons.append(f"printed number {card.number}")
                score += 1
            else:
                failures.append(f"number {card.number} differs from {criteria.number}")
        if criteria.printed_total is not None:
            if card.set.printed_total == criteria.printed_total:
                reasons.append(f"printed denominator {criteria.printed_total}")
                score += 1
            elif card.set.printed_total is None:
                failures.append(
                    "printed denominator unavailable; API total is not a substitute"
                )
            else:
                failures.append(
                    f"printed denominator {card.set.printed_total} differs "
                    f"from {criteria.printed_total}"
                )
        hints = (
            ("set name", criteria.set_name, card.set.name, normalize_name),
            ("set symbol URL", criteria.set_symbol, card.set.symbol_url, str),
            ("release year", criteria.year, _release_year(card.set.release_date), str),
            ("rarity", criteria.rarity, card.rarity, normalize_name),
        )
        for label, wanted, actual, normalize in hints:
            if wanted is None:
                continue
            if actual is None or actual == "":
                reasons.append(f"{label} unavailable; hint unverified")
            elif normalize(str(wanted)) == normalize(str(actual)):
                reasons.append(f"{label} confirmed: {actual}")
                score += 1
            else:
                failures.append(f"{label} {actual} differs from {wanted}")
        if failures:
            rejected.append(CardRejection(card, tuple(failures)))
        else:
            candidates.append(CardCandidate(card, tuple(reasons), score))
    candidates.sort(key=lambda item: (-item.score, item.card.id))
    rejected.sort(
        key=lambda item: (
            -SequenceMatcher(None, wanted_name, normalize_name(item.card.name)).ratio(),
            len(item.reasons),
            item.card.id,
        )
    )
    diagnostics = (
        f"Inspected {len(unique)} unique provider card(s); "
        f"accepted {len(candidates)}, rejected {len(rejected)}.",
        "The printed denominator is checked against printedTotal only; "
        "API total is retained separately.",
    )
    return MatchResult(tuple(candidates), diagnostics, tuple(rejected))
