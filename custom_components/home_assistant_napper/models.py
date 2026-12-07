"""Data models and state derivation for Napper."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, tzinfo
from typing import Any


def parse_datetime(value: Any, *, default_tz: tzinfo = UTC) -> datetime | None:
    """Parse an API timestamp without failing the whole coordinator update."""
    if not isinstance(value, str) or not value:
        return None

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=default_tz)
    return parsed


@dataclass(frozen=True, slots=True)
class NapperTokens:
    """Authentication tokens returned by Napper."""

    account_id: str
    id_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    id_token_expires_at: int | None = None
    refresh_token_expires_at: int | None = None


@dataclass(frozen=True, slots=True)
class NapperBaby:
    """A baby attached to a Napper account."""

    id: str
    name: str
    is_owner: bool

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> NapperBaby:
        """Create a baby from an API object."""
        return cls(
            id=str(data["id"]),
            name=str(data.get("name") or "Baby"),
            is_owner=bool(data.get("isOwner", False)),
        )


@dataclass(frozen=True, slots=True)
class NapperPause:
    """A pause inside an activity log."""

    start: datetime | None
    end: datetime | None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> NapperPause:
        """Create a pause from an API object."""
        return cls(
            start=parse_datetime(data.get("start")),
            end=parse_datetime(data.get("end")),
        )


@dataclass(frozen=True, slots=True)
class NapperLog:
    """An activity log returned by Napper."""

    id: str | None
    category: str
    is_open: bool
    start: datetime | None
    end: datetime | None
    pauses: tuple[NapperPause, ...]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> NapperLog:
        """Create a log from an API object."""
        pauses = data.get("pauses")
        return cls(
            id=str(data["id"]) if data.get("id") is not None else None,
            category=str(data.get("category") or "UNKNOWN").upper(),
            is_open=bool(data.get("isOpen", False)),
            start=parse_datetime(data.get("start")),
            end=parse_datetime(data.get("end")),
            pauses=tuple(
                NapperPause.from_dict(item)
                for item in pauses
                if isinstance(item, Mapping)
            )
            if isinstance(pauses, list)
            else (),
        )

    @property
    def is_paused(self) -> bool:
        """Return whether the log has an unfinished pause."""
        return any(pause.end is None for pause in self.pauses)


@dataclass(frozen=True, slots=True)
class NapperPrediction:
    """An upcoming nap as supplied by Napper."""

    expected_at: datetime
    duration_minutes: int | None


@dataclass(frozen=True, slots=True)
class NapperBabyState:
    """Home Assistant-facing state for one baby."""

    baby: NapperBaby
    sleeping: bool
    napping: bool
    nap_paused: bool
    night_waking: bool
    sleep_state: str
    sleep_started_at: datetime | None
    awake_started_at: datetime | None
    sleep_duration_minutes: int | None
    awake_duration_minutes: int | None
    prediction: NapperPrediction | None


def _latest(values: tuple[datetime | None, ...], now: datetime) -> datetime | None:
    return max(
        (value for value in values if value is not None and value <= now), default=None
    )


def _elapsed_minutes(since: datetime | None, now: datetime) -> int | None:
    if since is None or since > now:
        return None
    return int((now - since).total_seconds() // 60)


def _nap_minutes(nap: NapperLog, now: datetime) -> int | None:
    if nap.start is None or nap.start > now:
        return None
    # Clamp recorded pauses to the nap and count overlaps only once.
    intervals = sorted(
        (max(pause.start, nap.start), min(pause.end, now))
        for pause in nap.pauses
        if pause.start is not None and pause.end is not None
    )
    counted_until = nap.start
    paused_seconds = 0.0
    for start, end in intervals:
        start = max(start, counted_until)
        if end > start:
            paused_seconds += (end - start).total_seconds()
            counted_until = end
    return int(((now - nap.start).total_seconds() - paused_seconds) // 60)


def derive_baby_state(
    baby: NapperBaby,
    logs: tuple[NapperLog, ...],
    *,
    now: datetime | None = None,
    prediction: NapperPrediction | None = None,
) -> NapperBabyState:
    """Calculate durations only when a recorded timestamp supports them."""
    now = now or datetime.now(tz=UTC)
    logs = tuple(log for log in logs if log.start is not None and log.start <= now)
    last_wake = _latest(
        tuple(log.start for log in logs if log.category == "WOKE_UP"), now
    )
    bedtime = _latest(
        tuple(log.start for log in logs if log.category == "BED_TIME"), now
    )
    closed_nap_end = _latest(
        tuple(log.end for log in logs if log.category == "NAP" and not log.is_open),
        now,
    )
    last_awake = _latest((closed_nap_end, last_wake), now)

    recent_naps = sorted(
        (
            log
            for log in logs
            if log.category == "NAP"
            and log.is_open
            and (last_awake is None or log.start >= last_awake)
        ),
        key=lambda log: log.start,
        reverse=True,
    )
    nap = next((log for log in recent_naps if not log.is_paused), None)
    paused_nap = next((log for log in recent_naps if log.is_paused), None)
    night_events = tuple(
        log
        for log in logs
        if log.category == "NIGHT_WAKING"
        and (last_wake is None or log.start > last_wake)
    )
    night_awake = _latest(tuple(log.start for log in night_events if log.is_open), now)
    night_resumed = _latest(
        tuple(log.end for log in night_events if not log.is_open), now
    )

    sleep_start = None
    awake_start = None
    asleep_for = None
    if nap is not None:
        status = "napping"
        sleep_start = nap.start
        asleep_for = _nap_minutes(nap, now)
    elif paused_nap is not None:
        status = "nap_paused"
        sleep_start = paused_nap.start
        awake_start = _latest(
            tuple(pause.start for pause in paused_nap.pauses if pause.end is None), now
        )
    elif night_awake is not None and (
        night_resumed is None or night_awake > night_resumed
    ):
        status = "night_waking"
        awake_start = night_awake
    elif bedtime is not None and (last_awake is None or bedtime > last_awake):
        status = "night_sleeping"
        sleep_start = _latest((bedtime, night_resumed), now)
        asleep_for = _elapsed_minutes(sleep_start, now)
    elif last_awake is not None:
        status = "awake"
        awake_start = last_awake
    else:
        status = "unknown"

    return NapperBabyState(
        baby=baby,
        sleeping=status in {"napping", "night_sleeping"},
        napping=status == "napping",
        nap_paused=paused_nap is not None,
        night_waking=status == "night_waking",
        sleep_state=status,
        sleep_started_at=sleep_start,
        awake_started_at=awake_start,
        sleep_duration_minutes=asleep_for,
        awake_duration_minutes=_elapsed_minutes(awake_start, now),
        prediction=prediction,
    )
