"""Base entity classes for Songpal integration."""

from __future__ import annotations

import logging

from songpal.containers import SettingCandidate, SettingsEntry

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import SongpalCoordinator

_LOGGER = logging.getLogger(__name__)

# Icons for specific settings
_SETTINGS_ICONS: dict[str, str] = {
    "sound-night": "mdi:power-sleep",
    "sound-voice": "mdi:account-voice",
}


class SongpalEntity(CoordinatorEntity[SongpalCoordinator]):
    """Base class for Songpal entities."""

    _attr_has_entity_name = True

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device information for the current Songpal device."""
        # Get base device info and override the name with configured name
        base_info = self.coordinator.data.device_info
        return DeviceInfo(
            connections=base_info["connections"],
            identifiers=base_info["identifiers"],
            manufacturer=base_info["manufacturer"],
            model=base_info["model"],
            name=self.coordinator.name,
            sw_version=base_info["sw_version"],
        )


class SongpalSettingEntity(SongpalEntity):
    """Base class for Songpal entities that represent a device setting."""

    def __init__(self, coordinator: SongpalCoordinator, setting: SettingsEntry) -> None:
        """Initialize a Songpal setting entity."""
        super().__init__(coordinator)

        self._setting = setting
        self._attr_translation_key = setting.titleTextID
        self._attr_unique_id = (
            f"{self.coordinator.data.unique_id}-{setting.titleTextID}"
        )
        self._attr_entity_category = EntityCategory.CONFIG

        # Set icon if we have a specific one for this setting
        if icon := _SETTINGS_ICONS.get(setting.titleTextID):
            self._attr_icon = icon

        _LOGGER.debug("Creating setting entity for %s", setting.titleTextID)

    @property
    def candidates(self) -> list[SettingCandidate]:
        """Return the list of candidates for this setting."""
        if self._setting.titleTextID not in self.coordinator.data.settings:
            return []
        return self.coordinator.data.settings[self._setting.titleTextID].candidate

    @property
    def _current_value(self) -> str | None:
        """Return the current value of this setting."""
        if self._setting.titleTextID not in self.coordinator.data.settings:
            return None
        return self.coordinator.data.settings[self._setting.titleTextID].currentValue

    @property
    def available(self) -> bool:
        """Return whether the setting is available to change."""
        return (
            super().available
            and self._setting.titleTextID in self.coordinator.data.settings
            and self.coordinator.data.settings[self._setting.titleTextID].isAvailable
        )

    async def async_update_setting(
        self, value_or_candidate: str | SettingCandidate
    ) -> None:
        """Update the value of this setting on the device."""
        if isinstance(value_or_candidate, SettingCandidate):
            value = value_or_candidate.value
        else:
            value = value_or_candidate

        _LOGGER.debug(
            "[%s] Setting '%s' to '%s'",
            self.coordinator.name,
            self._setting.titleTextID,
            value,
        )

        await self.coordinator.device.services[self._setting.apiMapping.service][
            self._setting.apiMapping.setApi["name"]
        ]({"settings": [{"target": self._setting.apiMapping.target, "value": value}]})
