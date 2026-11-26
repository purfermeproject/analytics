"""Swiggy Instamart processor (sales, inventory, city performance, ads).

Instamart sales reports state consumer-facing sales (GMV). Brand revenue is
derived through the configurable revenue-realisation rule in Settings, never
assumed equal to consumer sales.
"""
from __future__ import annotations

from .base import BaseProcessor


class InstamartProcessor(BaseProcessor):
    source_platform = "instamart"
    label = "Swiggy Instamart"
    path_keywords = ["instamart", "swiggy", "im_"]
