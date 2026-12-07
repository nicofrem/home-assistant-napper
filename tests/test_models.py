"""Tests for Napper state derivation."""

from datetime import UTC, datetime

from custom_components.home_assistant_napper.models import (
    NapperBaby,
    NapperLog,
    derive_baby_state,
)

BABY = NapperBaby(id="baby-1", name="Test Baby", is_owner=True)


def log(
    category: str,
    start: str,
    *,
    is_open: bool = False,
    end: str | None = None,
    pauses: list[dict[str, str | None]] | None = None,
) -> NapperLog:
    """Create a sanitized log fixture."""
    return NapperLog.from_dict(
        {
            "id": f"{category.lower()}-1",
            "category": category,
            "isOpen": is_open,
            "start": start,
            "end": end,
            "pauses": pauses or [],
        }
    )


def test_active_nap_and_nursing_can_overlap() -> None:
    logs = (
        log("NAP", "2026-09-15T13:00:00+00:00", is_open=True),
        log("NURSING", "2026-09-15T13:10:00+00:00", is_open=True),
    )

    state = derive_baby_state(BABY, logs)

    assert state.sleeping is True
    assert state.napping is True
    assert state.sleep_state == "napping"
    assert state.sleep_started_at == datetime(2026, 9, 15, 13, tzinfo=UTC)


def test_paused_nap_is_open_but_not_sleeping() -> None:
    logs = (
        log(
            "NAP",
            "2026-09-15T13:00:00Z",
            is_open=True,
            pauses=[{"start": "2026-09-15T13:20:00Z", "end": None}],
        ),
    )

    state = derive_baby_state(BABY, logs)

    assert state.sleeping is False
    assert state.napping is False
    assert state.nap_paused is True
    assert state.sleep_state == "nap_paused"


def test_latest_night_marker_controls_night_sleep() -> None:
    bedtime = log("BED_TIME", "2026-09-14T19:00:00Z")
    woke_up = log("WOKE_UP", "2026-09-15T06:00:00Z")

    awake = derive_baby_state(BABY, (bedtime, woke_up))

    assert awake.sleeping is False
    assert awake.sleep_state == "awake"


def test_bedtime_without_later_wake_means_night_sleeping() -> None:
    logs = (
        log("WOKE_UP", "2026-09-14T06:00:00Z"),
        log("BED_TIME", "2026-09-14T19:00:00Z"),
    )

    state = derive_baby_state(BABY, logs)

    assert state.sleeping is True
    assert state.sleep_state == "night_sleeping"


def test_open_night_waking_interrupts_night_sleep() -> None:
    logs = (
        log("BED_TIME", "2026-09-14T19:00:00Z"),
        log("NIGHT_WAKING", "2026-09-15T01:00:00Z", is_open=True),
    )

    state = derive_baby_state(BABY, logs)

    assert state.sleeping is False
    assert state.night_waking is True
    assert state.sleep_state == "night_waking"


def test_awake_timer_uses_closed_nap_after_morning_wake() -> None:
    state = derive_baby_state(
        BABY,
        (
            log("WOKE_UP", "2026-09-15T07:00:00Z"),
            log("NAP", "2026-09-15T13:00:00Z", end="2026-09-15T13:30:00Z"),
            log("NURSING", "2026-09-15T13:40:00Z"),
        ),
        now=datetime(2026, 9, 15, 14, tzinfo=UTC),
    )

    assert state.awake_started_at == datetime(2026, 9, 15, 13, 30, tzinfo=UTC)
    assert state.awake_duration_minutes == 30
    assert state.sleep_duration_minutes is None


def test_sleep_timer_excludes_a_finished_nap_pause() -> None:
    state = derive_baby_state(
        BABY,
        (
            log(
                "NAP",
                "2026-09-15T13:00:00Z",
                is_open=True,
                pauses=[
                    {"start": "2026-09-15T13:20:00Z", "end": "2026-09-15T13:25:00Z"}
                ],
            ),
        ),
        now=datetime(2026, 9, 15, 13, 40, tzinfo=UTC),
    )

    assert state.sleep_duration_minutes == 35
    assert state.awake_duration_minutes is None


def test_open_night_waking_counts_time_since_waking_after_midnight() -> None:
    state = derive_baby_state(
        BABY,
        (
            log("BED_TIME", "2026-09-14T20:00:00Z"),
            log("NIGHT_WAKING", "2026-09-15T01:10:00Z", is_open=True),
        ),
        now=datetime(2026, 9, 15, 1, 30, tzinfo=UTC),
    )

    assert state.awake_duration_minutes == 20


def test_night_sleep_timer_restarts_when_night_waking_ends() -> None:
    state = derive_baby_state(
        BABY,
        (
            log("BED_TIME", "2026-09-14T20:00:00Z"),
            log("NIGHT_WAKING", "2026-09-15T01:10:00Z", end="2026-09-15T01:20:00Z"),
        ),
        now=datetime(2026, 9, 15, 1, 30, tzinfo=UTC),
    )

    assert state.sleep_started_at == datetime(2026, 9, 15, 1, 20, tzinfo=UTC)
    assert state.sleep_duration_minutes == 10


def test_no_timing_evidence_does_not_invent_a_wake_time() -> None:
    state = derive_baby_state(
        BABY,
        (log("NURSING", "2026-09-15T06:00:00Z"),),
        now=datetime(2026, 9, 15, 6, 10, tzinfo=UTC),
    )

    assert state.sleep_state == "unknown"
    assert state.awake_duration_minutes is None
    assert state.sleep_duration_minutes is None


def test_explicit_new_wake_ends_a_stale_open_nap() -> None:
    state = derive_baby_state(
        BABY,
        (
            log("NAP", "2026-09-15T13:00:00Z", is_open=True),
            log("WOKE_UP", "2026-09-15T13:30:00Z"),
        ),
        now=datetime(2026, 9, 15, 13, 40, tzinfo=UTC),
    )

    assert state.sleep_state == "awake"
    assert state.awake_duration_minutes == 10
