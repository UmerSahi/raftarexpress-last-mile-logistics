"""CLI to generate synthetic RaftarExpress logistics data (dev or 1.5M-order prod mode)."""

from __future__ import annotations

import argparse
import json

from app.core.config import get_settings
from app.data_generation.generator import SyntheticLogisticsGenerator


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Generate synthetic RaftarExpress data.")
    parser.add_argument(
        "--mode",
        choices=["development", "supabase_free", "representative", "production"],
        default=settings.generation_mode,
        help="development (7d x 500), supabase_free (60d x 2000 ~130k, <120MB in PostGIS), representative (60d x 2500 = ~163k), or production (60d x 25000 = 1.5M+)",
    )
    parser.add_argument("--seed", type=int, default=settings.random_seed)
    args = parser.parse_args()

    if args.mode == "production":
        daily, days, riders = settings.prod_daily_orders, settings.prod_days, settings.prod_riders
    elif args.mode == "supabase_free":
        daily, days, riders = 2000, 60, 800
    elif args.mode == "representative":
        daily, days, riders = 2500, 60, 800
    else:
        daily, days, riders = settings.dev_daily_orders, settings.dev_days, settings.dev_riders

    gen = SyntheticLogisticsGenerator(
        daily_orders=daily,
        num_days=days,
        num_riders=riders,
        seed=args.seed,
        h3_resolution=settings.h3_resolution,
        ramadan_start_day=settings.ramadan_start_day,
        ramadan_end_day=settings.ramadan_end_day,
    )
    summary = gen.generate_to_directory()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
