"""Platform processor registry. To add a marketplace (Blinkit, Zepto, ...),
add a processor here, a source in ``app/platforms.py`` and templates."""
from __future__ import annotations

from .amazon import AmazonAdsProcessor, AmazonSellerProcessor
from .base import BaseProcessor, ParseContext
from .flipkart import FlipkartAdsProcessor, FlipkartSellerProcessor
from .google_ads import GoogleAdsProcessor
from .instamart import InstamartProcessor
from .meta import MetaAdsProcessor
from .shopify import ShopifyProcessor

PROCESSORS: dict[str, BaseProcessor] = {
    p.source_platform: p
    for p in (
        AmazonAdsProcessor(), AmazonSellerProcessor(), FlipkartAdsProcessor(), FlipkartSellerProcessor(),
        ShopifyProcessor(), MetaAdsProcessor(), GoogleAdsProcessor(), InstamartProcessor(),
    )
}


def get_processor(name: str | None) -> BaseProcessor:
    return PROCESSORS.get(name or "", BaseProcessor())


def platform_keywords() -> dict[str, list[str]]:
    return {k: p.path_keywords for k, p in PROCESSORS.items()}


__all__ = ["PROCESSORS", "BaseProcessor", "ParseContext", "get_processor", "platform_keywords"]
