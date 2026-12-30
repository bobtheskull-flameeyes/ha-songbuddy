"""Update platform for Songpal devices."""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalEntity, async_call_device

# The coordinator fetches state centrally; actions are serialized so the
# device only ever handles one command at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Songpal update entity from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities([SongpalUpdateEntity(coordinator)])


class SongpalUpdateEntity(SongpalEntity, UpdateEntity):
    """Firmware update entity for Songpal devices."""

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_entity_category = EntityCategory.CONFIG
    _attr_supported_features = UpdateEntityFeature.INSTALL
    _attr_translation_key = "firmware"

    def __init__(self, coordinator: SongpalCoordinator) -> None:
        """Initialize the firmware update entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.data.unique_id}-firmware"

    @property
    def auto_update(self) -> bool:
        """Return whether auto-update is enabled on the device."""
        auto_update_setting = self.coordinator.data.settings.get("system-autoupdate")
        if auto_update_setting is None:
            return False
        return auto_update_setting.currentValue == "on"

    @property
    def installed_version(self) -> str:
        """Return the currently installed firmware version."""
        return self.coordinator.data.system_information.version

    @property
    def latest_version(self) -> str | None:
        """Return the latest available firmware version, if any."""
        sw_update_info = self.coordinator.data.sw_update_info
        if sw_update_info.isUpdatable and sw_update_info.swInfo:
            return sw_update_info.swInfo.updatableVersion
        # Return the installed version when no update is available, so the
        # entity reports as up to date rather than unknown.
        return self.installed_version

    @property
    def release_summary(self) -> str | None:
        """Return the device-provided summary of the available update."""
        sw_update_info = self.coordinator.data.sw_update_info
        if sw_update_info.isUpdatable and sw_update_info.swInfo:
            return sw_update_info.swInfo.swInfo or None
        return None

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install the firmware update."""
        if version is not None and version != self.latest_version:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_update_version",
                translation_placeholders={"version": version},
            )
        await async_call_device(
            "install the firmware update",
            self.coordinator.device.activate_system_update,
        )
        await self.coordinator.async_request_refresh()
