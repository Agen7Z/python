"""
Orchestration service for lead intelligence pipeline.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lead_intelligence.models.business import Business
    from lead_intelligence.search.service import SearchService

from lead_intelligence.services.deduplicator import merge_businesses
from lead_intelligence.services.scorer import update_business_score


class LeadProcessingService:
    """Orchestrates search → extract → merge → score pipeline."""

    def __init__(self, search_service: SearchService):
        self.search_service = search_service

    async def process_lead(self, business_data: Business, new_data: Business) -> Business:
        """
        Merge new data into existing lead and update scores.
        """
        # 1. Merge
        merged = merge_businesses(business_data, new_data)

        # 2. Score
        update_business_score(merged)

        return merged
