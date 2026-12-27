"""Use the frozen tzdata wheel; reject ambiguous or nonexistent local instants."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from functools import lru_cache
from importlib.metadata import version
from importlib.resources import files
from zoneinfo import ZoneInfo

from jobs.common.point_in_time.models import TemporalError


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise TemporalError("temporal instants require an explicit timezone")
    return value.astimezone(UTC)


def tzdata_version() -> str:
    return version("tzdata")


@lru_cache(maxsize=128)
def zone(name: str) -> ZoneInfo:
    if not re.fullmatch(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*", name):
        raise TemporalError("unsupported IANA timezone")
    try:
        with files("tzdata.zoneinfo").joinpath(*name.split("/")).open("rb") as stream:
            return ZoneInfo.from_file(stream, key=name)
    except (FileNotFoundError, ValueError):
        raise TemporalError("unsupported IANA timezone") from None


def localize(value: datetime, timezone: str, *, fold: int | None = None) -> datetime:
    if value.tzinfo is not None or fold not in (None, 0, 1):
        raise TemporalError("localization requires naive wall time and an explicit valid fold")
    location = zone(timezone)
    candidates = {}
    for choice in (0, 1):
        aware = value.replace(tzinfo=location, fold=choice)
        instant = aware.astimezone(UTC)
        back = instant.astimezone(location)
        if back.replace(tzinfo=None) == value and back.fold == choice:
            candidates[choice] = instant
    if not candidates:
        raise TemporalError("nonexistent local time")
    if len(candidates) > 1 and fold is None:
        raise TemporalError("ambiguous local time requires an explicit fold")
    selected = 0 if fold is None else fold
    if selected not in candidates:
        raise TemporalError("fold does not identify this local instant")
    return candidates[selected]
