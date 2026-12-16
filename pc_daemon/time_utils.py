from datetime import UTC, datetime


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC (treating naive datetimes as UTC)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def to_local_time(dt: datetime) -> datetime:
    """Convert an aware datetime to local wall-clock time; leave naive datetimes as-is."""
    return dt.astimezone() if dt.tzinfo is not None else dt
