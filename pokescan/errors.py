"""Public exceptions shared by library clients and the command-line adapter."""


class PokeScanError(Exception):
    """Base class for expected, user-facing PokeScan failures."""


class ConfigurationError(PokeScanError):
    """Required configuration is missing or invalid."""


class NetworkError(PokeScanError):
    """A provider request could not complete successfully."""


class ParsingError(PokeScanError):
    """A provider response does not satisfy the expected data shape."""


class SearchError(PokeScanError):
    """A provider could not execute a card search."""


class MatchingError(PokeScanError):
    """Search criteria are invalid or cannot be matched."""


class PricingError(PokeScanError):
    """A provider returned unusable pricing data."""
