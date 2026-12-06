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
    symbol_url: str | None = None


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
    set_name: str | None = None
    set_symbol: str | None = None
    year: int | None = None
    rarity: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip() or not any(c.isalnum() for c in self.name):
            raise MatchingError("Card name must contain a letter or number.")
        if self.printed_total is not None and self.printed_total <= 0:
            raise MatchingError("Printed set total must be positive.")
        for label, value in (
            ("set name", self.set_name),
            ("set symbol", self.set_symbol),
            ("rarity", self.rarity),
        ):
            if value is not None and not value.strip():
                raise MatchingError(f"The {label} hint must not be empty.")
        if self.year is not None and not 1 <= self.year <= 9999:
            raise MatchingError("Release year must be between 1 and 9999.")


@dataclass(frozen=True)
class CardCandidate:
    """A legitimate match plus the evidence used by the local matcher."""

    card: Card
    reasons: tuple[str, ...] = ()
    score: int = 0


@dataclass(frozen=True)
class CardRejection:
    """A retrieved printing and the explicit reasons it failed local matching."""

    card: Card
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class MatchResult:
    """Zero, one, or many candidates are normal data, not CLI exceptions."""

    candidates: tuple[CardCandidate, ...]
    diagnostics: tuple[str, ...] = ()
    rejected: tuple[CardRejection, ...] = ()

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


@dataclass(frozen=True)
class PricingFailure:
    card_id: str
    message: str


@dataclass(frozen=True)
class PricingBatch:
    """Independent pricing successes and failures; one failure cannot erase others."""

    reports: tuple[PokemonCardPriceReport, ...]
    failures: tuple[PricingFailure, ...]
