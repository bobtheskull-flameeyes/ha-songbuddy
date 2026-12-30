"""Switch platform for Songpal devices."""

from __future__ import annotations

from typing import Any

from songpal.containers import SettingsEntry

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalSettingEntity

# The coordinator fetches state centrally; actions are serialized so the
# device only ever handles one command at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Songpal switch entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        SongpalSwitchEntity(coordinator, setting)
        for setting in coordinator.settings_definitions
        if setting.type == "booleanTarget"
    )


class SongpalSwitchEntity(SongpalSettingEntity, SwitchEntity):
    """Representation of a Songpal boolean setting as a switch entity."""

    def __init__(self, coordinator: SongpalCoordinator, setting: SettingsEntry) -> None:
        """Initialize the Songpal switch entity."""
        super().__init__(coordinator, setting)

    @property
    def is_on(self) -> bool | None:
        """Return true if the switch is on, or None if unknown."""
        if self._current_value is None:
            return None
        return self._current_value == "on"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self.async_update_setting("on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self.async_update_setting("off")
