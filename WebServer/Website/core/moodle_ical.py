from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import requests
from icalendar import Calendar

from ScrapingServer.Standardization.ExtractedTask import ExtractedTask


MOODLE_HOST = "courses.ctda.hcmus.edu.vn"
MOODLE_EXPORT_PATH = "/calendar/export_execute.php"
MOODLE_CALENDAR_URL = f"https://{MOODLE_HOST}/calendar/view.php"
MAX_FEED_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_EVENTS = 5000
VN_TZ = timezone(timedelta(hours=7))


class MoodleCalendarError(ValueError):
    """A safe, user-facing Moodle calendar feed error."""


def validate_moodle_calendar_url(url: str) -> str:
    clean_url = url.strip()
    try:
        parsed = urlsplit(clean_url)
        port = parsed.port
    except ValueError:
        raise MoodleCalendarError("Invalid Moodle calendar URL") from None

    if (
        parsed.scheme.lower() != "https"
        or parsed.hostname != MOODLE_HOST
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path != MOODLE_EXPORT_PATH
        or not parsed.query
        or parsed.fragment
    ):
        raise MoodleCalendarError(
            "Use the private calendar export URL from Moodle"
        )
    return clean_url


def _validate_redirect_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise MoodleCalendarError("Moodle calendar redirect is invalid") from None

    if (
        parsed.scheme.lower() != "https"
        or parsed.hostname != MOODLE_HOST
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise MoodleCalendarError("Moodle calendar redirected to an invalid host")
    return url


def load_moodle_calendar(url: str) -> Calendar:
    current_url = validate_moodle_calendar_url(url)

    for redirect_count in range(MAX_REDIRECTS + 1):
        try:
            response = requests.get(
                current_url,
                timeout=(5, 30),
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException:
            raise MoodleCalendarError(
                "Could not connect to Moodle to retrieve the calendar feed"
            ) from None

        try:
            if response.is_redirect:
                location = response.headers.get("Location")
                if not location or redirect_count == MAX_REDIRECTS:
                    raise MoodleCalendarError(
                        "Moodle calendar feed redirected too many times"
                    )
                current_url = _validate_redirect_url(
                    urljoin(current_url, location)
                )
                continue

            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                content.extend(chunk)
                if len(content) > MAX_FEED_BYTES:
                    raise MoodleCalendarError(
                        "Moodle calendar feed is larger than the allowed limit"
                    )
        except requests.HTTPError:
            raise MoodleCalendarError(
                f"Moodle returned HTTP {response.status_code} while loading the calendar"
            ) from None
        except requests.RequestException:
            raise MoodleCalendarError(
                "Could not retrieve the Moodle calendar feed"
            ) from None
        finally:
            response.close()

        try:
            calendar = Calendar.from_ical(bytes(content))
        except (TypeError, ValueError):
            raise MoodleCalendarError(
                "Moodle did not return a valid iCalendar feed"
            ) from None
        if calendar.name != "VCALENDAR":
            raise MoodleCalendarError(
                "Moodle did not return a valid iCalendar feed"
            )
        return calendar

    raise MoodleCalendarError("Could not retrieve the Moodle calendar feed")


def _as_vn_datetime(property_value: Any) -> datetime | None:
    if property_value is None:
        return None

    value = getattr(property_value, "dt", property_value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
        return value.astimezone(VN_TZ)
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    return None


def _moodle_event_url(value: Any) -> str:
    if value:
        candidate = urljoin(MOODLE_CALENDAR_URL, str(value))
        try:
            parsed = urlsplit(candidate)
            port = parsed.port
        except ValueError:
            parsed = None
            port = None
        if (
            parsed is not None
            and parsed.scheme.lower() == "https"
            and parsed.hostname == MOODLE_HOST
            and port in (None, 443)
            and parsed.username is None
            and parsed.password is None
        ):
            return candidate
    return MOODLE_CALENDAR_URL


def parse_moodle_calendar(
    calendar: Calendar,
    user_id: str,
    *,
    now: datetime | None = None,
) -> list[ExtractedTask]:
    updated_at = now or datetime.now(VN_TZ)
    tasks: list[ExtractedTask] = []

    for event in calendar.walk("VEVENT"):
        if len(tasks) >= MAX_EVENTS:
            raise MoodleCalendarError("Moodle calendar contains too many events")
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue

        title = str(event.get("SUMMARY", "")).strip()
        if not title:
            continue

        deadline = _as_vn_datetime(event.get("DUE"))
        if deadline is None:
            deadline = _as_vn_datetime(event.get("DTSTART"))
        if deadline is None:
            continue

        description_value = event.get("DESCRIPTION")
        description = str(description_value).strip() if description_value else None
        tasks.append(
            ExtractedTask(
                user_id=user_id,
                title=title,
                type="assignment",
                description=description or None,
                deadline=deadline,
                source_url=_moodle_event_url(event.get("URL")),
                source_platform="Moodle",
                updated_at=updated_at,
            )
        )
    return tasks


def fetch_moodle_calendar_tasks(url: str, user_id: str) -> list[ExtractedTask]:
    return parse_moodle_calendar(load_moodle_calendar(url), user_id)
