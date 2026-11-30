"""Typed domain data. This module has no CLI or HTTP dependencies."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from .errors import MatchingError


class CardCondition(StrEnum):
    """Standard condition labels; unknown provider labels are retained as strings."""

    NEAR_MINT = "Near Mint"
    LIGHTLY_PLAYED = "Lightly Played"
    MODERATELY_PLAYED = "Moderately Played"
    HEAVILY_PLAYED = "Heavily Played"
    DAMAGED = "Damaged"


@dataclass(frozen=True)
class CardVariant:
    """One provider's printing/finish and its optional market price."""

    name: str
    market_price: float | None = None


@dataclass(frozen=True)
class CardSet:
    """Printed denominator and API set size are deliberately separate facts."""

    id: str
    name: str
    printed_total: int | None
    total: int | None
    release_date: str | None = None


@dataclass(frozen=True)
class Card:
    """A normalized card printing, independent of the source JSON and Click."""

    id: str
    name: str
    number: str
    set: CardSet
    rarity: str | None = None
    tcgplayer_url: str | None = None
    variants: tuple[CardVariant, ...] = ()


@dataclass(frozen=True)
class SearchCriteria:
    """The denominator is the physical card's printed total, never API total."""

    name: str
    number: str | None = None
    printed_total: int | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise MatchingError("Card name must not be empty.")
        if self.printed_total is not None and self.printed_total <= 0:
            raise MatchingError("Printed set total must be positive.")


@dataclass(frozen=True)
class CardCandidate:
    """A legitimate match plus the evidence used by the local matcher."""

    card: Card
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class MatchResult:
    """Zero, one, or many candidates are normal data, not CLI exceptions."""

    candidates: tuple[CardCandidate, ...]
    diagnostics: tuple[str, ...] = ()

    @property
    def ambiguous(self) -> bool:
        return len(self.candidates) > 1


@dataclass(frozen=True)
class ConditionPrice:
    variant: str
    condition: CardCondition | str
    market_price: float | None
    low_sale_price: float | None
    high_sale_price: float | None
    quantity_sold: int | None
    transaction_count: int | None
    bucket_start_date: str | None
    sku_id: str | None


@dataclass(frozen=True)
class PokemonCardPriceReport:
    """The existing JSON report shape, now returned as library data."""

    pokemon_tcg_id: str
    tcgplayer_product_id: int | None
    name: str
    set_name: str
    number: str
    printed_total: int | None
    total: int | None
    rarity: str | None
    release_date: str | None
    pokemon_tcg_url: str | None
    tcgplayer_redirect_url: str | None
    pokemon_api_market_prices: dict[str, float] = field(default_factory=dict)
    condition_prices: list[ConditionPrice] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-compatible fields using the prototype's public names."""
        return asdict(self)
