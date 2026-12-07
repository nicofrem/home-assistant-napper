"""Tests for Napper config entry setup."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_assistant_napper.const import (
    CONF_ACCOUNT_ID,
    CONF_BABY_ID,
    CONF_DEVICE_ID,
    CONF_ID_TOKEN,
    CONF_POLL_INTERVAL_SECONDS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.home_assistant_napper.models import (
    NapperBaby,
    NapperLog,
    NapperPrediction,
)


async def test_setup_creates_sleep_and_forecast_entities(hass) -> None:
    """Verify that the configured profile publishes duration and prediction."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="account-1",
        data={
            CONF_ACCOUNT_ID: "account-1",
            CONF_BABY_ID: "baby-1",
            CONF_DEVICE_ID: "device-1",
            CONF_ID_TOKEN: "id-token",
            CONF_REFRESH_TOKEN: "refresh-token",
        },
    )
    entry.add_to_hass(hass)

    baby = NapperBaby(id="baby-1", name="Test Baby", is_owner=True)
    nap = NapperLog.from_dict(
        {
            "id": "nap-1",
            "category": "NAP",
            "isOpen": True,
            "start": "2026-09-15T13:00:00Z",
            "pauses": [],
        }
    )

    now = datetime(2026, 9, 15, 13, 42, tzinfo=UTC)
    next_nap = datetime(2026, 9, 15, 16, 0, tzinfo=UTC)
    with (
        patch(
            "custom_components.home_assistant_napper.coordinator.dt_util.now",
            return_value=now,
        ),
        patch(
            "custom_components.home_assistant_napper.async_get_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_babies",
            new=AsyncMock(return_value=(baby,)),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_next_nap",
            new=AsyncMock(return_value=NapperPrediction(next_nap, 45)),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_today",
            new=AsyncMock(return_value=(nap,)),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.test_baby_sleeping").state == "on"
    assert hass.states.get("binary_sensor.test_baby_napping").state == "on"
    assert hass.states.get("sensor.test_baby_sleep_state").state == "napping"
    assert hass.states.get("sensor.test_baby_sleep_started_at").state == (
        "2026-09-15T13:00:00+00:00"
    )

    assert hass.states.get("sensor.test_baby_asleep_for").state == "42"
    assert (
        hass.states.get("sensor.test_baby_next_nap").state
        == "2026-09-15T16:00:00+00:00"
    )
    assert hass.states.get("sensor.test_baby_expected_nap_duration").state == "45"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_only_options_changes_reload_integration(hass) -> None:
    """Test token updates do not reload, while option updates do."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="account-1",
        data={
            CONF_ACCOUNT_ID: "account-1",
            CONF_BABY_ID: "baby-1",
            CONF_DEVICE_ID: "device-1",
            CONF_ID_TOKEN: "id-token",
            CONF_REFRESH_TOKEN: "refresh-token",
        },
    )
    entry.add_to_hass(hass)
    baby = NapperBaby(id="baby-1", name="Test Baby", is_owner=True)

    with (
        patch(
            "custom_components.home_assistant_napper.async_get_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_babies",
            new=AsyncMock(return_value=(baby,)),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_next_nap",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_today",
            new=AsyncMock(return_value=()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=60)

    with patch.object(
        hass.config_entries, "async_reload", new=AsyncMock(return_value=True)
    ) as async_reload:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_ID_TOKEN: "new-id-token"}
        )
        await hass.async_block_till_done()
        async_reload.assert_not_awaited()

        hass.config_entries.async_update_entry(
            entry, options={CONF_POLL_INTERVAL_SECONDS: 120}
        )
        await hass.async_block_till_done()
        async_reload.assert_awaited_once_with(entry.entry_id)

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_schedule_error_does_not_break_sleep_entities(hass) -> None:
    from custom_components.home_assistant_napper.api import NapperApiError

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="account-1",
        data={
            CONF_ACCOUNT_ID: "account-1",
            CONF_BABY_ID: "baby-1",
            CONF_DEVICE_ID: "device-1",
            CONF_ID_TOKEN: "id-token",
            CONF_REFRESH_TOKEN: "refresh-token",
        },
    )
    entry.add_to_hass(hass)
    nap = NapperLog.from_dict(
        {
            "id": "nap-1",
            "category": "NAP",
            "isOpen": True,
            "start": "2026-09-15T13:00:00Z",
        }
    )
    with (
        patch(
            "custom_components.home_assistant_napper.coordinator.dt_util.now",
            return_value=datetime(2026, 9, 15, 13, 42, tzinfo=UTC),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_babies",
            new=AsyncMock(
                return_value=(
                    NapperBaby(id="baby-1", name="Test Baby", is_owner=True),
                    NapperBaby(id="baby-2", name="Other Baby", is_owner=True),
                )
            ),
        ),
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_today",
            new=AsyncMock(return_value=(nap,)),
        ) as get_today,
        patch(
            "custom_components.home_assistant_napper.api.NapperApiClient.async_get_next_nap",
            new=AsyncMock(side_effect=NapperApiError("Schedule unavailable")),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.test_baby_sleeping").state == "on"
    assert hass.states.get("sensor.test_baby_asleep_for").state == "42"
    assert hass.states.get("sensor.test_baby_next_nap").state == "unavailable"
    assert hass.states.get("binary_sensor.other_baby_sleeping") is None
    assert get_today.await_count == 1
    assert await hass.config_entries.async_unload(entry.entry_id)
