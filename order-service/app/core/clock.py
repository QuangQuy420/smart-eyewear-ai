"""Time rules of this service.

Code works with aware UTC datetimes and the database stores UTC. The HTTP API and the saga events
carry Vietnam local time without an offset, and saga logs are grouped by Vietnam day.
"""
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

LOCAL_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_local(moment: datetime) -> datetime:
    """`moment` as Vietnam local time without an offset."""
    return moment.astimezone(LOCAL_ZONE).replace(tzinfo=None)


def local_day_bounds(day: date) -> tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of a Vietnam day."""
    start = datetime.combine(day, time.min, tzinfo=LOCAL_ZONE)
    return start, start + timedelta(days=1)
