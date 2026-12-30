"""Switch platform for Songpal devices."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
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
    """Set up Songpal switch entities from a config entry."""
    coordinator = entry.runtime_data

    entities = [
        SongpalSwitchEntity(coordinator, setting)
        for setting in coordinator.settings_definitions
        if setting.type == "booleanTarget"
    ]

    async_add_entities(entities)


class SongpalSwitchEntity(SongpalSettingEntity, SwitchEntity):
    """Representation of a Songpal boolean setting as a switch entity."""

    def __init__(self, coordinator: SongpalCoordinator, setting) -> None:
        """Initialize the Songpal switch entity."""
        super().__init__(coordinator, setting)
        # Use setting title as name
        self._attr_name = setting.title

    @property
    def is_on(self) -> bool:
        """Return true if the switch is on."""
        return self._current_value == "on"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self.async_update_setting("on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self.async_update_setting("off")
