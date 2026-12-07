"""Data coordinator for the Napper integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    NapperApiClient,
    NapperApiError,
    NapperAuthenticationError,
    NapperRateLimitError,
)
from .const import (
    CONF_BABY_ID,
    CONF_POLL_INTERVAL_SECONDS,
    DEFAULT_POLL_INTERVAL_SECONDS,
    DOMAIN,
)
from .models import NapperBaby, NapperBabyState, derive_baby_state

_LOGGER = logging.getLogger(__name__)


class NapperDataUpdateCoordinator(DataUpdateCoordinator[dict[str, NapperBabyState]]):
    """Coordinate the shared Napper polling cycle."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: NapperApiClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(
                    CONF_POLL_INTERVAL_SECONDS, DEFAULT_POLL_INTERVAL_SECONDS
                )
            ),
            always_update=False,
        )
        self.client = client
        self._selected_baby_id: str = entry.data[CONF_BABY_ID]
        self.baby: NapperBaby | None = None

    async def _async_setup(self) -> None:
        """Load stable account metadata before the first poll."""
        try:
            babies = await self.client.async_get_babies()
        except NapperAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                "Napper credentials are no longer valid"
            ) from err
        except NapperApiError as err:
            raise UpdateFailed(f"Unable to load Napper babies: {err}") from err

        self.baby = next(
            (baby for baby in babies if baby.id == self._selected_baby_id), None
        )
        if self.baby is None:
            raise UpdateFailed("The selected profile is no longer available in Napper")

    async def _async_update_data(self) -> dict[str, NapperBabyState]:
        """Refresh observed sleep and keep forecasts optional."""
        baby = self.baby
        if baby is None:
            raise UpdateFailed("The selected Napper profile is not loaded")
        now = dt_util.now()
        try:
            logs = await self.client.async_get_today(baby.id, now)
        except NapperAuthenticationError:
            raise ConfigEntryAuthFailed(
                "Napper credentials are no longer valid"
            ) from None
        except NapperRateLimitError:
            raise UpdateFailed("Napper rate limit reached", retry_after=60) from None
        except NapperApiError:
            raise UpdateFailed("Unable to read sleep records from Napper") from None

        try:
            prediction = await self.client.async_get_next_nap(baby.id, now)
        except NapperApiError:
            # The private schedule endpoint can be unavailable independently.
            prediction = None
        return {baby.id: derive_baby_state(baby, logs, now=now, prediction=prediction)}
