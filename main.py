#!/usr/bin/env python3
import argparse
import sys
from datetime import date, datetime

from auth import StravaAuthError, authenticate, get_valid_access_token
from strava_client import StravaApiError, StravaClient


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date '{value}'. Use YYYY-MM-DD."
        ) from exc


def cmd_auth(_: argparse.Namespace) -> int:
    authenticate()
    return 0


def cmd_list_bikes(args: argparse.Namespace) -> int:
    client = StravaClient(get_valid_access_token())
    bikes = client.list_bikes_from_activities(max_pages=args.scan_pages)
    if not bikes:
        print(
            "No bikes found in recent activities. "
            "Set gear on at least one ride in Strava, or pass --bike-id directly."
        )
        return 1

    print("Bikes found in your activities:\n")
    for bike in bikes:
        print(f"  {bike['id']}  {bike['name']}")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    if args.start_date > args.end_date:
        print("Error: --start-date must be on or before --end-date.")
        return 1

    client = StravaClient(get_valid_access_token())

    try:
        bike = client.get_gear(args.bike_id)
    except StravaApiError as exc:
        print(f"Error: Could not find bike with id '{args.bike_id}'.")
        print(exc)
        print("Run `python main.py list-bikes` to discover valid bike IDs.")
        return 1

    bike_name = bike.get("name", args.bike_id)
    print(
        f"Target bike: {bike_name} ({args.bike_id})\n"
        f"Date range: {args.start_date} to {args.end_date}\n"
        f"Mode: {'DRY RUN' if args.dry_run else 'LIVE UPDATE'}\n"
    )

    matched = 0
    updated = 0
    skipped = 0

    for activity in client.iter_activities_in_range(args.start_date, args.end_date):
        if not client.is_ride_activity(activity):
            continue

        matched += 1
        activity_id = activity["id"]
        activity_name = activity.get("name", "Unnamed activity")
        activity_date = activity.get("start_date_local", activity.get("start_date", ""))[:10]
        current_gear_id = activity.get("gear_id")

        if current_gear_id == args.bike_id:
            skipped += 1
            print(f"  skip  {activity_date}  {activity_id}  {activity_name}  (already set)")
            continue

        current_gear_name = "none"
        if activity.get("gear"):
            current_gear_name = activity["gear"].get("name", current_gear_id or "none")

        if args.dry_run:
            print(
                f"  plan  {activity_date}  {activity_id}  {activity_name}  "
                f"{current_gear_name} -> {bike_name}"
            )
            updated += 1
            continue

        client.update_activity_gear(activity_id, args.bike_id)
        updated += 1
        print(
            f"  done  {activity_date}  {activity_id}  {activity_name}  "
            f"{current_gear_name} -> {bike_name}"
        )

    print(
        f"\nSummary: {matched} ride(s) in range, "
        f"{updated} {'would be ' if args.dry_run else ''}updated, "
        f"{skipped} already had the target bike."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Update Strava activity gear (bike) for activities in a date range."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    auth_parser = subparsers.add_parser("auth", help="Authenticate with Strava OAuth")
    auth_parser.set_defaults(func=cmd_auth)

    bikes_parser = subparsers.add_parser(
        "list-bikes",
        help="List bike gear IDs discovered from your recent activities",
    )
    bikes_parser.add_argument(
        "--scan-pages",
        type=int,
        default=10,
        help="Number of activity pages to scan (100 activities per page, default: 10)",
    )
    bikes_parser.set_defaults(func=cmd_list_bikes)

    update_parser = subparsers.add_parser(
        "update",
        help="Set the bike gear on ride activities in a date range",
    )
    update_parser.add_argument(
        "--start-date",
        type=parse_date,
        required=True,
        help="Start date inclusive (YYYY-MM-DD)",
    )
    update_parser.add_argument(
        "--end-date",
        type=parse_date,
        required=True,
        help="End date inclusive (YYYY-MM-DD)",
    )
    update_parser.add_argument(
        "--bike-id",
        required=True,
        help="Strava gear id for the target bike (starts with 'b')",
    )
    update_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without updating Strava",
    )
    update_parser.set_defaults(func=cmd_update)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        return args.func(args)
    except (StravaAuthError, StravaApiError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())