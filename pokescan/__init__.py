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
from .matching import match_cards, normalize_name, normalize_number
from .models import (
    Card,
    CardCandidate,
    CardCondition,
    CardRejection,
    CardSet,
    CardVariant,
    ConditionPrice,
    MatchResult,
    PokemonCardPriceReport,
    PricingBatch,
    PricingFailure,
    SearchCriteria,
)
from .service import build_report, lookup_cards, price_candidates

__all__ = [
    "ApiSettings",
    "Card",
    "CardCandidate",
    "CardCondition",
    "CardRejection",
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
    "PricingBatch",
    "PricingFailure",
    "SearchCriteria",
    "SearchError",
    "build_report",
    "lookup_cards",
    "match_cards",
    "normalize_name",
    "normalize_number",
    "price_candidates",
]
