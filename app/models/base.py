"""Helpers shared by the models."""
from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    """Current UTC time without tzinfo: every stored timestamp is naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat(timespec='seconds') + 'Z' if value else None
