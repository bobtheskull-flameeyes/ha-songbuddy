"""Number platform for Songpal devices."""

from __future__ import annotations

import logging

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalSettingEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Songpal number entities from a config entry."""
    coordinator = entry.runtime_data

    entities = [
        SongpalNumberEntity(coordinator, setting)
        for setting in coordinator.settings_definitions
        if setting.type in {"integerTarget", "doubleNumberTarget"}
    ]

    async_add_entities(entities)


class SongpalNumberEntity(SongpalSettingEntity, NumberEntity):
    """Representation of a Songpal numeric setting as a number entity."""

    def __init__(self, coordinator: SongpalCoordinator, setting) -> None:
        """Initialize the Songpal number entity."""
        super().__init__(coordinator, setting)
        # Use setting title as name
        self._attr_name = setting.title

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        if self._current_value is None:
            return None
        return float(self._current_value)

    @property
    def native_min_value(self) -> float:
        """Return the minimum value."""
        if not self.candidates:
            return 0
        return float(self.candidates[0].min)

    @property
    def native_max_value(self) -> float:
        """Return the maximum value."""
        if not self.candidates:
            return 100
        return float(self.candidates[0].max)

    @property
    def native_step(self) -> float:
        """Return the step size."""
        if not self.candidates:
            return 1
        return float(self.candidates[0].step)

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""
        if self._setting.type == "integerTarget":
            normalized_value = str(int(value))
        else:
            normalized_value = str(value)

        await self.async_update_setting(normalized_value)
