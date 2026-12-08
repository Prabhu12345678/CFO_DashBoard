"""Plan customer premium rankings within a region or business line."""

from dataclasses import dataclass
import re
from typing import Optional


@dataclass(frozen=True)
class GroupedPremiumRanking:
    count: int
    fiscal_year: Optional[str]
    group_label: str

    @property
    def group_member(self) -> str:
        return "Country.region" if self.group_label == "region" else "BusinessLine.businessLineName"

    @classmethod
    def match(cls, question: str) -> Optional["GroupedPremiumRanking"]:
        prompt = " ".join(question.casefold().split()).rstrip("?.!")
        match = re.fullmatch(
            r"(?:(?:who are|show(?: me)?|list) )?(?:the )?top ([1-9]\d{0,3}|10000)"
            r" (?:(?:highest )?premium[- ]paying (?:customers?|clients?)"
            r"|(?:customers?|clients?) (?:by (?:actual )?|paying (?:the )?(?:highest|heigest|hieght) )premiums?)"
            r" (?:by(?: each)?|per|in each|for each) (region|business line)"
            r"(?: (?:for |in )?fy\s*(20\d{2}))?",
            prompt,
        )
        return cls(int(match[1]), match[3], match[2]) if match else None

    def filters(self) -> list[dict]:
        if self.fiscal_year:
            return [{"member": "Time.fiscalYear", "operator": "equals", "values": [self.fiscal_year]}]
        return []

    def group_query(self) -> dict:
        return {
            "measures": ["Variance.recordCount"], "dimensions": [self.group_member],
            "filters": self.filters(), "order": {self.group_member: "asc"},
        }

    def ranking_query(self) -> dict:
        return {
            "measures": ["Variance.actualPremium"],
            "dimensions": [self.group_member, "Customer.customerCode", "Customer.customerName"],
            "filters": self.filters(),
            "order": {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"},
            "limit": self.count,
        }
