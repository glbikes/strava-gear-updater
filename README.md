# Strava Gear Updater

Python CLI to bulk-update the **Gear → Bike** field on Strava ride activities within a date range.

## Prerequisites

1. A [Strava API application](https://www.strava.com/settings/api)
2. Python 3.10+

When creating the Strava app, set the **Authorization Callback Domain** to `localhost` (or whatever host you use in `STRAVA_REDIRECT_URI`).

## Setup

```bash
cd strava-gear-updater
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your Strava `client_id` and `client_secret`.

## Usage

### 1. Authenticate

```bash
python main.py auth
```

This opens your browser for Strava OAuth and saves tokens to `.strava_tokens.json`.

Required scopes: `activity:read_all`, `activity:write` (includes private activities).

### 2. Find your bike ID

```bash
python main.py list-bikes
```

This scans recent activities and prints bike gear IDs (they start with `b`). If you already know the ID, you can skip this step.

You can also copy a bike ID from an activity in Strava that already has the correct bike assigned.

### 3. Preview changes (recommended)

```bash
python main.py update \
  --start-date 2025-01-01 \
  --end-date 2025-06-30 \
  --bike-id b1234567890 \
  --dry-run
```

### 4. Apply updates

```bash
python main.py update \
  --start-date 2025-01-01 \
  --end-date 2025-06-30 \
  --bike-id b1234567890
```

## Behavior

- Only ride-like activities are updated (`Ride`, `MountainBikeRide`, `GravelRide`, `VirtualRide`, etc.)
- Activities that already have the target bike are skipped
- Date range is inclusive (`--start-date` through `--end-date`)
- Rate limits are handled automatically (waits and retries on HTTP 429)

## Notes

- Access tokens expire after ~6 hours; the script refreshes them automatically using the saved refresh token.
- Private activities (`Only You` visibility) are included via the `activity:read_all` scope. Re-run `python main.py auth` if you authenticated before this scope was added.
- Strava API rate limit is 600 requests per 15 minutes. Large date ranges with many rides may take a while.