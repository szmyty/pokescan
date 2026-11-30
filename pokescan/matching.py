"""Local matching over typed provider records; ambiguity is returned as data."""

from __future__ import annotations

from collections.abc import Iterable

from .models import Card, CardCandidate, MatchResult, SearchCriteria


def match_cards(cards: Iterable[Card], criteria: SearchCriteria) -> MatchResult:
    """Match a name and optional physical card number/printed denominator."""
    candidates = []
    inspected = 0
    for card in cards:
        inspected += 1
        if card.name.casefold() != criteria.name.casefold():
            continue
        reasons = ["exact name"]
        if criteria.number is not None:
            if card.number != str(criteria.number):
                continue
            reasons.append("card number")
        if criteria.printed_total is not None:
            if card.set.printed_total != criteria.printed_total:
                continue
            reasons.append("printed set total")
        candidates.append(CardCandidate(card, tuple(reasons)))
    return MatchResult(tuple(candidates), (f"Inspected {inspected} provider card(s).",))
