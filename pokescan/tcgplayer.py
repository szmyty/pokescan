"""TCGplayer product resolution and condition-pricing provider adapter."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping
from typing import Any

from .errors import ParsingError, PricingError
from .http import HttpClient
from .models import Card, CardCondition, ConditionPrice

TCGPLAYER_PRICE_HISTORY_URL = (
    "https://infinite-api.tcgplayer.com/price/history/{product_id}/detailed"
)


def _price(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        result = float(value)
        if not math.isfinite(result) or result < 0:
            raise ValueError
        return result
    except (TypeError, ValueError, OverflowError) as error:
        raise PricingError("TCGplayer returned an invalid price.") from error


def _count(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        result = int(value)
        if isinstance(value, bool) or result < 0 or float(value) != result:
            raise ValueError
        return result
    except (TypeError, ValueError, OverflowError) as error:
        raise ParsingError("TCGplayer returned an invalid sale count.") from error


def condition_prices_from_api(payload: Any) -> list[ConditionPrice]:
    """Read the provider's most recent bucket without inventing missing prices."""
    if not isinstance(payload, Mapping) or not isinstance(payload.get("result"), list):
        raise ParsingError("TCGplayer returned an invalid price-history response.")
    prices = []
    for row in payload["result"]:
        if not isinstance(row, Mapping) or not isinstance(row.get("buckets", []), list):
            raise ParsingError("TCGplayer returned an invalid price-history row.")
        buckets = row.get("buckets", [])
        latest = buckets[0] if buckets else {}
        if not isinstance(latest, Mapping):
            raise ParsingError("TCGplayer returned an invalid price-history bucket.")
        bucket_date = latest.get("bucketStartDate")
        if bucket_date is not None and not isinstance(bucket_date, str):
            raise ParsingError("TCGplayer returned an invalid price-history date.")
        label = str(row.get("condition") or "Unknown")
        condition: CardCondition | str
        try:
            condition = CardCondition(label)
        except ValueError:
            condition = label
        prices.append(
            ConditionPrice(
                variant=str(row.get("variant") or "Unknown"),
                condition=condition,
                market_price=_price(latest.get("marketPrice")),
                low_sale_price=_price(latest.get("lowSalePrice")),
                high_sale_price=_price(latest.get("highSalePrice")),
                quantity_sold=_count(latest.get("quantitySold")),
                transaction_count=_count(latest.get("transactionCount")),
                bucket_start_date=bucket_date,
                sku_id=str(row["skuId"]) if row.get("skuId") is not None else None,
            )
        )
    return prices


class TCGplayerClient:
    def __init__(
        self,
        http: HttpClient | None = None,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.http = http if http is not None else HttpClient()
        self.log = logger if logger is not None else lambda _: None

    def resolve_product(self, card: Card) -> tuple[int | None, str | None]:
        """Resolve a Pokémon API product link without guessing an absent product."""
        if not card.tcgplayer_url:
            return None, None
        response = self.http.get(
            card.tcgplayer_url,
            purpose="TCGplayer product resolution",
            allow_redirects=True,
        )
        self.http.require_success(response, purpose="TCGplayer product resolution")
        match = re.search(r"/product/(\d+)", response.url)
        return (int(match.group(1)) if match else None), response.url

    def fetch_condition_prices(self, product_id: int) -> list[ConditionPrice]:
        """Fetch condition history using the prototype's existing public endpoint."""
        self.log(f"Fetching condition prices for product {product_id}.")
        response = self.http.get(
            TCGPLAYER_PRICE_HISTORY_URL.format(product_id=product_id),
            purpose="TCGplayer condition pricing",
            params={"range": "quarter"},
            headers={
                "Accept": "application/json",
                "Origin": "https://www.tcgplayer.com",
                "Referer": "https://www.tcgplayer.com/",
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/148.0.0.0 Safari/537.36"
                ),
            },
        )
        self.http.require_success(response, purpose="TCGplayer condition pricing")
        return condition_prices_from_api(
            self.http.json(response, purpose="TCGplayer condition pricing")
        )
