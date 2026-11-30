"""Small injectable requests adapter with domain-level failure categories."""

from __future__ import annotations

from typing import Any

import requests

from .errors import NetworkError, ParsingError


class HttpClient:
    def __init__(self, session: requests.Session | None = None) -> None:
        self.session = session if session is not None else requests.Session()

    def get(self, url: str, *, purpose: str, **kwargs: Any) -> requests.Response:
        try:
            return self.session.get(url, timeout=30, **kwargs)
        except requests.RequestException as error:
            raise NetworkError(f"Unable to contact {purpose}.") from error

    @staticmethod
    def require_success(response: requests.Response, *, purpose: str) -> None:
        try:
            response.raise_for_status()
        except requests.HTTPError as error:
            raise NetworkError(
                f"{purpose} returned HTTP {response.status_code}."
            ) from error

    @staticmethod
    def json(response: requests.Response, *, purpose: str) -> Any:
        try:
            return response.json()
        except ValueError as error:
            raise ParsingError(f"{purpose} returned invalid JSON.") from error
