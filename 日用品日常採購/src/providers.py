"""Store provider interface.

The default provider is a dry run: it turns an approved plan into an
order draft and never charges anything. To connect a real store,
implement ``place_order`` against that store's official API and read
credentials from environment variables / GitHub Secrets — never commit
passwords, tokens, or payment details to the repository.
"""

from __future__ import annotations

from typing import Any, Protocol


class StoreProvider(Protocol):
    def place_order(self, plan: dict[str, Any]) -> dict[str, Any]:
        """Place an order for an already-approved plan."""
        ...


class DryRunProvider:
    """Creates an order draft without contacting any store."""

    def place_order(self, plan: dict[str, Any]) -> dict[str, Any]:
        return {
            "status": "draft_only",
            "message": "尚未連接商店 API；這只是訂單草稿，沒有下單或付款。",
            "items": plan.get("items_to_order", []),
            "total_estimated_cost": plan.get("total_estimated_cost", 0),
            "currency": plan.get("currency", "TWD"),
        }
