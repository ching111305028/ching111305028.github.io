"""Reorder planning logic for household supplies.

The "AI" part is deliberately explainable rather than a black box:
recent usage is smoothed with an exponential moving average, blended
with the user's baseline estimate, and combined with lead time and a
safety buffer to decide when to reorder and how much to buy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass
class PlannedItem:
    name: str
    category: str
    store: str
    stock: float
    predicted_daily_usage: float
    days_left: float | None
    packs_to_order: int
    units_to_order: float
    estimated_cost: float
    priority: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "store": self.store,
            "stock": self.stock,
            "predicted_daily_usage": round(self.predicted_daily_usage, 4),
            "days_left": None if self.days_left is None else round(self.days_left, 1),
            "packs_to_order": self.packs_to_order,
            "units_to_order": self.units_to_order,
            "estimated_cost": round(self.estimated_cost, 2),
            "priority": self.priority,
            "reason": self.reason,
        }


def predict_daily_usage(item: dict[str, Any], alpha: float = 0.35) -> float:
    """Predict daily usage from baseline + recent usage history.

    ``usage_history`` is a list of daily amounts, oldest first. More
    recent days get more weight through exponential smoothing.
    """
    baseline = float(item.get("daily_usage", 0) or 0)
    history = [float(v) for v in item.get("usage_history", []) if float(v) >= 0]
    if not history:
        return baseline

    smoothed = history[0]
    for value in history[1:]:
        smoothed = alpha * value + (1 - alpha) * smoothed

    if baseline <= 0:
        return smoothed
    # Trust observed behaviour more, but keep the user's estimate as an anchor.
    return 0.7 * smoothed + 0.3 * baseline


def _priority(days_left: float | None, lead_time_days: float) -> str:
    if days_left is None:
        return "low"
    if days_left <= lead_time_days:
        return "urgent"
    if days_left <= lead_time_days + 3:
        return "high"
    if days_left <= lead_time_days + 7:
        return "normal"
    return "low"


_PRIORITY_RANK = {"urgent": 0, "high": 1, "normal": 2, "low": 3}


def build_order_plan(config: dict[str, Any]) -> dict[str, Any]:
    settings = config.get("settings", {})
    lead_time_days = float(settings.get("lead_time_days", 2))
    safety_days = float(settings.get("safety_days", 3))
    budget_cap = settings.get("budget_cap")
    budget_cap = float(budget_cap) if budget_cap is not None else None
    currency = settings.get("currency", "TWD")

    candidates: list[PlannedItem] = []
    watchlist: list[dict[str, Any]] = []

    for item in config.get("items", []):
        stock = float(item.get("stock", 0))
        usage = predict_daily_usage(item)
        days_left = (stock / usage) if usage > 0 else None
        reorder_point = float(item.get("reorder_point", 0))
        target_stock = float(item.get("target_stock", reorder_point))
        pack_size = float(item.get("pack_size", 1)) or 1
        pack_price = float(item.get("pack_price", 0))

        threshold_days = lead_time_days + safety_days
        due_by_time = days_left is not None and days_left <= threshold_days
        due_by_stock = stock <= reorder_point

        if not (due_by_time or due_by_stock):
            watchlist.append(
                {
                    "name": item["name"],
                    "stock": stock,
                    "days_left": None if days_left is None else round(days_left, 1),
                }
            )
            continue

        # Buy enough to get back to target stock, allowing for what will
        # be used while waiting for delivery.
        usage_during_lead = usage * lead_time_days
        units_needed = max(target_stock - stock + usage_during_lead, pack_size)
        packs = max(1, math.ceil(units_needed / pack_size))

        if due_by_time and due_by_stock:
            reason = f"庫存已低於補貨點，預估約 {days_left:.1f} 天用完"
        elif due_by_time:
            reason = f"預估約 {days_left:.1f} 天用完，已進入配送加安全庫存期間"
        else:
            reason = "庫存已低於補貨點"

        candidates.append(
            PlannedItem(
                name=item["name"],
                category=item.get("category", "日用品"),
                store=item.get("preferred_store", ""),
                stock=stock,
                predicted_daily_usage=usage,
                days_left=days_left,
                packs_to_order=packs,
                units_to_order=packs * pack_size,
                estimated_cost=packs * pack_price,
                priority=_priority(days_left, lead_time_days),
                reason=reason,
            )
        )

    candidates.sort(
        key=lambda p: (
            _PRIORITY_RANK[p.priority],
            p.days_left if p.days_left is not None else math.inf,
        )
    )

    to_order: list[PlannedItem] = []
    deferred: list[dict[str, Any]] = []
    total = 0.0
    for candidate in candidates:
        if budget_cap is not None and to_order and total + candidate.estimated_cost > budget_cap:
            entry = candidate.to_dict()
            entry["deferred_reason"] = "超過本次預算上限"
            deferred.append(entry)
            continue
        to_order.append(candidate)
        total += candidate.estimated_cost

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "currency": currency,
        "has_items": bool(to_order),
        "items_to_order": [p.to_dict() for p in to_order],
        "deferred": deferred,
        "watchlist": watchlist,
        "total_estimated_cost": round(total, 2),
        "budget_cap": budget_cap,
        "requires_approval": True,
    }


def render_markdown(plan: dict[str, Any]) -> str:
    currency = plan["currency"]
    lines = [
        "# 日用品補貨建議",
        "",
        f"產生時間：{plan['generated_at']}",
        "",
    ]

    if not plan["items_to_order"]:
        lines.append("目前沒有需要補貨的品項。")
    else:
        lines += [
            "## 建議訂購（需人工確認後才下單）",
            "",
            "| 品項 | 優先級 | 目前庫存 | 預估可用天數 | 建議包數 | 預估金額 | 原因 |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
        priority_labels = {
            "urgent": "緊急",
            "high": "高",
            "normal": "一般",
            "low": "低",
        }
        for item in plan["items_to_order"]:
            days = "—" if item["days_left"] is None else f"{item['days_left']:.1f}"
            lines.append(
                f"| {item['name']} | {priority_labels[item['priority']]} "
                f"| {item['stock']:g} | {days} "
                f"| {item['packs_to_order']} | {currency} {item['estimated_cost']:,.0f} "
                f"| {item['reason']} |"
            )
        lines += ["", f"**預估總額：{currency} {plan['total_estimated_cost']:,.0f}**"]

    if plan["deferred"]:
        lines += ["", "## 因預算上限延後"]
        lines += [f"- {item['name']}：{item['deferred_reason']}" for item in plan["deferred"]]

    if plan["watchlist"]:
        lines += ["", "## 觀察中（暫不需補貨）"]
        for item in plan["watchlist"]:
            days = "未知" if item["days_left"] is None else f"約 {item['days_left']:.1f} 天"
            lines.append(f"- {item['name']}：庫存 {item['stock']:g}，預估可用 {days}")

    lines += [
        "",
        "> 這是訂購建議草稿，不會自動付款。確認品項、數量、價格與配送方式後再下單。",
        "",
    ]
    return "\n".join(lines)
