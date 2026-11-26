"""Google Ads processor. UI exports include title/date-range preamble lines and
"Total:" summary rows, which the generic engine handles (header detection,
period detection and skip-row patterns)."""
from __future__ import annotations

from .base import BaseProcessor


class GoogleAdsProcessor(BaseProcessor):
    source_platform = "google_ads"
    label = "Google Ads"
    path_keywords = ["google", "adwords", "gads"]
