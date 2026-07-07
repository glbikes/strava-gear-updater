import time
from datetime import date, datetime, timezone

import requests

from config import RIDE_SPORT_TYPES, STRAVA_API_BASE


class StravaApiError(Exception):
    pass


class StravaClient:
    def __init__(self, access_token: str) -> None:
        self._session = requests.Session()
        self._session.headers.update({"Authorization": f"Bearer {access_token}"})

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        url = f"{STRAVA_API_BASE}{path}"
        response = self._session.request(method, url, timeout=30, **kwargs)

        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", "900"))
            print(f"Rate limit hit. Waiting {retry_after} seconds...")
            time.sleep(retry_after)
            response = self._session.request(method, url, timeout=30, **kwargs)

        if not response.ok:
            raise StravaApiError(
                f"{method} {path} failed ({response.status_code}): {response.text}"
            )
        return response

    @staticmethod
    def _to_epoch(day: date, end_of_day: bool = False) -> int:
        if end_of_day:
            dt = datetime.combine(day, datetime.max.time(), tzinfo=timezone.utc)
        else:
            dt = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
        return int(dt.timestamp())

    def get_gear(self, gear_id: str) -> dict:
        return self._request("GET", f"/gear/{gear_id}").json()

    def list_bikes_from_activities(self, max_pages: int = 10) -> list[dict]:
        bikes: dict[str, dict] = {}
        for page in range(1, max_pages + 1):
            activities = self._request(
                "GET",
                "/athlete/activities",
                params={"page": page, "per_page": 100},
            ).json()
            if not activities:
                break

            for activity in activities:
                gear = activity.get("gear")
                gear_id = activity.get("gear_id")
                if not gear_id or not gear_id.startswith("b"):
                    continue
                bikes[gear_id] = {
                    "id": gear_id,
                    "name": gear.get("name", "Unknown bike") if gear else "Unknown bike",
                }
        return sorted(bikes.values(), key=lambda bike: bike["name"].lower())

    def iter_activities_in_range(
        self,
        start_date: date,
        end_date: date,
    ):
        after = self._to_epoch(start_date)
        before = self._to_epoch(end_date, end_of_day=True)
        page = 1

        while True:
            activities = self._request(
                "GET",
                "/athlete/activities",
                params={
                    "after": after,
                    "before": before,
                    "page": page,
                    "per_page": 100,
                },
            ).json()
            if not activities:
                return

            for activity in activities:
                yield activity

            if len(activities) < 100:
                return
            page += 1

    @staticmethod
    def is_ride_activity(activity: dict) -> bool:
        sport_type = activity.get("sport_type")
        activity_type = activity.get("type")
        if sport_type in RIDE_SPORT_TYPES:
            return True
        return activity_type == "Ride"

    def update_activity_gear(self, activity_id: int, gear_id: str) -> dict:
        return self._request(
            "PUT",
            f"/activities/{activity_id}",
            data={"gear_id": gear_id},
        ).json()