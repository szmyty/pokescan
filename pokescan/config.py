"""Explicit environment configuration; credentials are never embedded in code."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from .errors import ConfigurationError


@dataclass(frozen=True)
class ApiSettings:
    pokemon_tcg_api_key: str = field(repr=False)

    def __post_init__(self) -> None:
        if not self.pokemon_tcg_api_key.strip():
            raise ConfigurationError(
                "Missing POKEMON_TCG_API_KEY environment variable."
            )

    @classmethod
    def from_environ(cls, environ: Mapping[str, str] | None = None) -> ApiSettings:
        source = os.environ if environ is None else environ
        return cls(source.get("POKEMON_TCG_API_KEY", ""))
