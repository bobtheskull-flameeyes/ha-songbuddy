"""Select platform for Songpal devices."""

from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalSettingEntity

_LOGGER = logging.getLogger(__name__)

# Settings handled by media_player entity (don't duplicate as select)
MEDIA_PLAYER_SETTINGS = {"soundField"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Songpal select entities from a config entry."""
    coordinator = entry.runtime_data

    entities = [
        SongpalSelectEntity(coordinator, setting)
        for setting in coordinator.settings_definitions
        if setting.type == "enumTarget"
        and setting.titleTextID not in MEDIA_PLAYER_SETTINGS
    ]

    async_add_entities(entities)


class SongpalSelectEntity(SongpalSettingEntity, SelectEntity):
    """Representation of a Songpal enum setting as a select entity."""

    def __init__(self, coordinator: SongpalCoordinator, setting) -> None:
        """Initialize the Songpal select entity."""
        super().__init__(coordinator, setting)
        # Use setting title as name since these are config entities
        self._attr_name = setting.title

    @property
    def options(self) -> list[str]:
        """Return the list of available options."""
        return [
            candidate.title for candidate in self.candidates if candidate.isAvailable
        ]

    @property
    def current_option(self) -> str | None:
        """Return the currently selected option."""
        for candidate in self.candidates:
            if candidate.value == self._current_value:
                return candidate.title
        return None

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        for candidate in self.candidates:
            if candidate.title == option:
                await self.async_update_setting(candidate)
                return
        _LOGGER.warning("Unable to select option '%s', no matching title found", option)
