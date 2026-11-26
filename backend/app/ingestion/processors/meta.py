"""Meta Ads (Facebook / Instagram) processor.

Meta exports either have a "Day" breakdown (daily rows) or only
"Reporting starts"/"Reporting ends" (one row per entity for the period); both
are supported by the template's ``range`` date mode. The attribution setting
column, when exported, is stored as the attribution window.
"""
from __future__ import annotations

from .base import BaseProcessor


class MetaAdsProcessor(BaseProcessor):
    source_platform = "meta_ads"
    label = "Meta Ads"
    path_keywords = ["meta", "facebook", "fb_", "fb ", "instagram"]
