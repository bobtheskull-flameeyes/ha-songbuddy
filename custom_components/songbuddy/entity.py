"""Base entity classes for the Songbuddy integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging

from songpal import SongpalException
from songpal.containers import SettingCandidate, SettingsEntry

from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SongpalCoordinator

_LOGGER = logging.getLogger(__name__)

# Icons for specific settings, keyed by the device-reported titleTextID.
# Setting entities have no translation key (their names come from the
# device), so icon translations cannot address them.
_SETTINGS_ICONS: dict[str, str] = {
    "sound-night": "mdi:power-sleep",
    "sound-voice": "mdi:account-voice",
}


async def async_call_device[T](description: str, call: Callable[[], Awaitable[T]]) -> T:
    """Call the device, translating library errors for the user.

    ``description`` names the action for the error message, for example
    ``"turn on"``. It is not logged separately: Home Assistant reports the
    raised exception, so logging it too would report it twice.
    """
    try:
        return await call()
    except SongpalException as ex:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="communication_error",
            translation_placeholders={"action": description, "error": str(ex)},
        ) from ex


class SongpalEntity(CoordinatorEntity[SongpalCoordinator]):
    """Base class for Songpal entities."""

    _attr_has_entity_name = True

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device information for the current Songpal device."""
        info = self.coordinator.data.device_info
        # The device registry name follows the configured name; the model
        # stays available as the model.
        return DeviceInfo(
            connections=info.connections,
            identifiers=info.identifiers,
            manufacturer=info.manufacturer,
            model=info.model,
            name=self.coordinator.name,
            serial_number=info.serial_number,
            sw_version=info.sw_version,
        )


class SongpalSettingEntity(SongpalEntity):
    """Base class for entities that represent a device setting."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SongpalCoordinator, setting: SettingsEntry) -> None:
        """Initialize a Songpal setting entity."""
        super().__init__(coordinator)

        self._setting = setting
        # Names come from the device, in the device's language. There is no
        # translation key: the set of settings is model-dependent, so a
        # strings entry cannot cover it, and a key without a translation
        # would only mislead.
        self._attr_name = setting.title or setting.titleTextID
        self._attr_unique_id = (
            f"{self.coordinator.data.unique_id}-{setting.titleTextID}"
        )
        if icon := _SETTINGS_ICONS.get(setting.titleTextID):
            self._attr_icon = icon

    @property
    def candidates(self) -> list[SettingCandidate]:
        """Return the list of candidates for this setting."""
        setting = self.coordinator.data.settings.get(self._setting.titleTextID)
        return setting.candidate if setting is not None else []

    @property
    def _current_value(self) -> str | None:
        """Return the current value of this setting."""
        setting = self.coordinator.data.settings.get(self._setting.titleTextID)
        return setting.currentValue if setting is not None else None

    @property
    def available(self) -> bool:
        """Return whether the setting is available to change."""
        setting = self.coordinator.data.settings.get(self._setting.titleTextID)
        return super().available and setting is not None and setting.isAvailable

    async def async_update_setting(
        self, value_or_candidate: str | SettingCandidate
    ) -> None:
        """Update the value of this setting on the device."""
        value = (
            value_or_candidate
            if isinstance(value_or_candidate, str)
            else value_or_candidate.value
        )
        mapping = self._setting.apiMapping
        if mapping is None or not mapping.setApi or not mapping.setApi.get("name"):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="setting_not_writable",
                translation_placeholders={"setting": self._setting.titleTextID},
            )

        _LOGGER.debug(
            "[%s] Setting '%s' to '%s'",
            self.coordinator.name,
            self._setting.titleTextID,
            value,
        )
        service = self.coordinator.device.services[mapping.service][
            mapping.setApi["name"]
        ]
        await async_call_device(
            f"set {self._setting.titleTextID}",
            lambda: service({"settings": [{"target": mapping.target, "value": value}]}),
        )
        # Push notifications normally confirm the change; request a
        # (debounced) refresh as well so a missed notification does not
        # leave the entity stale until the next poll.
        await self.coordinator.async_request_refresh()
