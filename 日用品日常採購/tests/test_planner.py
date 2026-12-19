import unittest

from src.planner import build_order_plan, predict_daily_usage


def config_with(items, **settings):
    base = {"lead_time_days": 2, "safety_days": 3, "budget_cap": 2000}
    base.update(settings)
    return {"settings": base, "items": items}


class PredictUsageTest(unittest.TestCase):
    def test_no_history_uses_baseline(self):
        self.assertEqual(predict_daily_usage({"daily_usage": 1.5}), 1.5)

    def test_recent_usage_weighs_more(self):
        item = {"daily_usage": 1, "usage_history": [1, 1, 1, 3, 3]}
        self.assertGreater(predict_daily_usage(item), 1.5)


class BuildPlanTest(unittest.TestCase):
    def test_low_stock_triggers_reorder_rounded_to_packs(self):
        plan = build_order_plan(
            config_with(
                [
                    {
                        "name": "衛生紙",
                        "stock": 6,
                        "daily_usage": 1.2,
                        "reorder_point": 8,
                        "target_stock": 36,
                        "pack_size": 12,
                        "pack_price": 299,
                    }
                ]
            )
        )
        self.assertTrue(plan["has_items"])
        item = plan["items_to_order"][0]
        self.assertEqual(item["packs_to_order"], 3)
        self.assertEqual(plan["total_estimated_cost"], 897)

    def test_sufficient_stock_goes_to_watchlist(self):
        plan = build_order_plan(
            config_with(
                [
                    {
                        "name": "牙膏",
                        "stock": 3,
                        "daily_usage": 0.03,
                        "reorder_point": 1,
                        "target_stock": 4,
                        "pack_size": 1,
                        "pack_price": 129,
                    }
                ]
            )
        )
        self.assertFalse(plan["has_items"])
        self.assertEqual(plan["watchlist"][0]["name"], "牙膏")

    def test_budget_cap_defers_lower_priority_items(self):
        plan = build_order_plan(
            config_with(
                [
                    {
                        "name": "急用品",
                        "stock": 0,
                        "daily_usage": 1,
                        "reorder_point": 1,
                        "target_stock": 5,
                        "pack_size": 1,
                        "pack_price": 800,
                    },
                    {
                        "name": "次要用品",
                        "stock": 4,
                        "daily_usage": 1,
                        "reorder_point": 5,
                        "target_stock": 10,
                        "pack_size": 1,
                        "pack_price": 800,
                    },
                ],
                budget_cap=1000,
            )
        )
        self.assertEqual([i["name"] for i in plan["items_to_order"]], ["急用品"])
        self.assertEqual(plan["deferred"][0]["name"], "次要用品")


if __name__ == "__main__":
    unittest.main()
