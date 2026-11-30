"""PokeScan core API. Importing this package never imports Click or starts I/O."""

from .config import ApiSettings
from .errors import (
    ConfigurationError,
    MatchingError,
    NetworkError,
    ParsingError,
    PokeScanError,
    PricingError,
    SearchError,
)
from .matching import match_cards
from .models import (
    Card,
    CardCandidate,
    CardCondition,
    CardSet,
    CardVariant,
    ConditionPrice,
    MatchResult,
    PokemonCardPriceReport,
    SearchCriteria,
)
from .service import build_report, lookup_cards

__all__ = [
    "ApiSettings",
    "Card",
    "CardCandidate",
    "CardCondition",
    "CardSet",
    "CardVariant",
    "ConditionPrice",
    "ConfigurationError",
    "MatchResult",
    "MatchingError",
    "NetworkError",
    "ParsingError",
    "PokeScanError",
    "PokemonCardPriceReport",
    "PricingError",
    "SearchCriteria",
    "SearchError",
    "build_report",
    "lookup_cards",
    "match_cards",
]
