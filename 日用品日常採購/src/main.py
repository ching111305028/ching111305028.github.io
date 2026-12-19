"""Command line entry point.

Examples:
    python -m src.main check
    python -m src.main check --output-json order_plan.json --output-md order_plan.md
    python -m src.main consume --item 衛生紙 --amount 2
    python -m src.main restock --item 衛生紙 --amount 24
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .planner import build_order_plan, render_markdown
from .providers import DryRunProvider

DEFAULT_CONFIG = Path("config/items.json")


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_config(path: Path, config: dict) -> None:
    path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def cmd_check(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    plan = build_order_plan(config)
    markdown = render_markdown(plan)
    print(markdown)

    if args.output_json:
        Path(args.output_json).write_text(
            json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if args.output_md:
        Path(args.output_md).write_text(markdown, encoding="utf-8")

    if args.draft_order:
        draft = DryRunProvider().place_order(plan)
        print(json.dumps(draft, ensure_ascii=False, indent=2))

    # Let GitHub Actions know whether to open an approval issue.
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as fh:
            fh.write(f"has_items={'true' if plan['has_items'] else 'false'}\n")
    return 0


def _adjust_stock(args: argparse.Namespace, delta_sign: int) -> int:
    config = load_config(args.config)
    for item in config.get("items", []):
        if item["name"] == args.item:
            item["stock"] = max(0, float(item.get("stock", 0)) + delta_sign * args.amount)
            save_config(args.config, config)
            print(f"{args.item} 庫存已更新為 {item['stock']:g}")
            return 0
    print(f"找不到品項：{args.item}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="日用品定期補貨 AI 助手")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="檢查庫存並產生補貨建議")
    check.add_argument("--output-json")
    check.add_argument("--output-md")
    check.add_argument(
        "--draft-order",
        action="store_true",
        help="同時產生訂單草稿（不會真的下單或付款）",
    )
    check.set_defaults(func=cmd_check)

    consume = sub.add_parser("consume", help="記錄消耗，扣減庫存")
    consume.add_argument("--item", required=True)
    consume.add_argument("--amount", type=float, required=True)
    consume.set_defaults(func=lambda a: _adjust_stock(a, -1))

    restock = sub.add_parser("restock", help="記錄到貨，增加庫存")
    restock.add_argument("--item", required=True)
    restock.add_argument("--amount", type=float, required=True)
    restock.set_defaults(func=lambda a: _adjust_stock(a, +1))

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
