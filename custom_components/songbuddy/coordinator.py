"""DataUpdateCoordinator for Songpal devices."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from datetime import timedelta
import hashlib
import logging
from typing import Any

from songpal import Device, SongpalException
from songpal.containers import (
    Input,
    InterfaceInfo,
    PlayInfo,
    Power,
    Setting,
    SettingsEntry,
    SoftwareUpdateInfo,
    Sysinfo,
    Volume,
)
from songpal.notification import (
    ChangeNotification,
    ConnectChange,
    ContentChange,
    PowerChange,
    SettingChange,
    SoftwareUpdateChange,
    VolumeChange,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Setting types that map onto a writable entity platform. Everything else the
# device reports (stringTarget such as the device name or time zone,
# nullTarget, and any future type) is not exposed: the old
# set_sound_setting action could not reach those either, as it only ever
# called audio/setSoundSettings.
ENTITY_SETTING_TYPES = frozenset(
    {"booleanTarget", "doubleNumberTarget", "enumTarget", "integerTarget"}
)

# Settings shown elsewhere, so no dedicated setting entity is created.
# versioninfo-version is the firmware version (update entity, and usually a
# stringTarget anyway); system-update is the firmware install action itself
# (update entity), not a boolean knob.
EXCLUDED_TITLE_TEXT_IDS = frozenset({"system-update", "versioninfo-version"})

type SongpalConfigEntry = ConfigEntry[SongpalCoordinator]


def flatten_settings(
    entries: list[SettingsEntry],
) -> tuple[list[SettingsEntry], list[dict[str, Any]]]:
    """Flatten a device settings tree into entity-backed setting definitions.

    Returns the definitions that get entities, plus a summary of the leaf
    settings that were skipped (for diagnostics). Initial-setup subtrees are
    skipped entirely: they duplicate the regular settings and are meant for
    first-time setup on the device, not for day-to-day control.
    """
    definitions: list[SettingsEntry] = []
    skipped: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _walk(entry: SettingsEntry) -> None:
        if entry.is_directory:
            if entry.usage == "initialSetting":
                return
            for sub_entry in entry.settings or []:
                _walk(sub_entry)
            return

        title_text_id = entry.titleTextID
        if title_text_id in EXCLUDED_TITLE_TEXT_IDS:
            skipped.append({"titleTextID": title_text_id, "type": entry.type})
            return
        if entry.type not in ENTITY_SETTING_TYPES:
            skipped.append({"titleTextID": title_text_id, "type": entry.type})
            return
        mapping = entry.apiMapping
        if mapping is None or not mapping.setApi or not mapping.setApi.get("name"):
            # Read-only or unmapped leaf: there is no setter to call.
            skipped.append({"titleTextID": title_text_id, "type": entry.type})
            return
        if title_text_id in seen:
            _LOGGER.debug("Ignoring duplicate setting definition %s", title_text_id)
            return
        seen.add(title_text_id)
        definitions.append(entry)

    for entry in entries:
        _walk(entry)
    return definitions, skipped


@dataclass
class SongpalState:
    """Container for all state data from a Songpal device."""

    system_information: Sysinfo
    interface_info: InterfaceInfo
    power: Power
    settings: dict[str, Setting]
    sw_update_info: SoftwareUpdateInfo
    volume: Volume
    inputs: list[Input]
    playing_content: PlayInfo | None
    fallback_unique_id: str

    @property
    def unique_id(self) -> str:
        """Return a unique ID for the device.

        Prefer the serial number, then a MAC address. Devices that report
        none of those fall back to a hash of the endpoint, so entities still
        get a stable (if address-bound) unique ID instead of ``None``.
        """
        return (
            self.system_information.serialNumber
            or self.system_information.macAddr
            or self.system_information.wirelessMacAddr
            or self.fallback_unique_id
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return the common device information of the Songpal device."""
        connections: set[tuple[str, str]] = set()
        for mac in (
            self.system_information.macAddr,
            self.system_information.wirelessMacAddr,
        ):
            if mac:
                connections.add((CONNECTION_NETWORK_MAC, format_mac(mac)))

        return DeviceInfo(
            connections=connections,
            identifiers={(DOMAIN, self.unique_id)},
            manufacturer="Sony Corporation",
            model=self.interface_info.modelName,
            name=self.interface_info.modelName,
            serial_number=self.system_information.serialNumber or None,
            sw_version=self.system_information.version,
        )


class SongpalCoordinator(DataUpdateCoordinator[SongpalState]):
    """Coordinator for a Songpal device.

    Push notifications are the primary update path; the 45 second poll is a
    fallback that also re-syncs anything a missed notification left stale.
    """

    config_entry: SongpalConfigEntry
    settings_definitions: list[SettingsEntry]
    skipped_settings: list[dict[str, Any]]

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SongpalConfigEntry,
        name: str,
        device: Device,
    ) -> None:
        """Initialize the Songpal coordinator."""
        self.device = device
        self.settings_definitions = []
        self.skipped_settings = []
        self._listener_task: asyncio.Task[None] | None = None
        self._settings_tree_stale = True
        self._failed_settings: set[str] = set()

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=name,
            update_interval=timedelta(seconds=45),
            # Push notifications mutate the current state in place, so
            # listeners must be notified even though the object is the same.
            always_update=True,
        )

    @property
    def listener_running(self) -> bool:
        """Return whether the push notification listener is running."""
        return self._listener_task is not None and not self._listener_task.done()

    async def _handle_notification(self, change: ChangeNotification) -> None:
        """Handle a push notification from the device."""
        _LOGGER.debug("[%s] Received notification: %r", self.name, change)

        if self.data is None:
            return

        new_data = self.data

        if isinstance(change, PowerChange):
            new_data.power = change
        elif isinstance(change, SettingChange):
            new_setting = new_data.settings.get(change.titleTextID)
            if new_setting is None:
                if any(
                    skipped["titleTextID"] == change.titleTextID
                    for skipped in self.skipped_settings
                ):
                    _LOGGER.debug(
                        "[%s] Ignoring change for unexposed setting %s",
                        self.name,
                        change.titleTextID,
                    )
                    return
                # A setting we have never seen: the tree may have changed
                # (for example after a firmware update). Re-read it on the
                # next refresh; new entities still need a reload.
                _LOGGER.info(
                    "[%s] Received change for unknown setting %s, "
                    "re-reading the settings tree",
                    self.name,
                    change.titleTextID,
                )
                self._settings_tree_stale = True
                await self.async_request_refresh()
                return

            new_setting.currentValue = change.currentValue
            if change.isAvailable is not None:
                new_setting.isAvailable = change.isAvailable

            if new_setting.type != change.type:
                _LOGGER.debug(
                    "[%s] Setting %s changed type from %s to %s",
                    self.name,
                    change.target,
                    new_setting.type,
                    change.type,
                )

            new_data.settings[change.titleTextID] = new_setting
        elif isinstance(change, SoftwareUpdateChange):
            new_data.sw_update_info = change
        elif isinstance(change, VolumeChange):
            # Volume notification lacks min/max/step; update changed values
            # only. Volume.is_muted is a read-only property derived from
            # mute, so it must not be assigned to.
            new_data.volume.volume = change.volume
            new_data.volume.output = change.output
            new_data.volume.mute = "on" if change.mute else "off"
        elif isinstance(change, ContentChange):
            new_data.playing_content = change
            if change.is_input:
                for inp in new_data.inputs:
                    inp.active = inp.uri == change.uri
        elif isinstance(change, ConnectChange):
            _LOGGER.warning("[%s] Disconnected: %r", self.name, change.exception)
            await self.async_request_refresh()
            return
        else:
            _LOGGER.debug("[%s] Unknown notification type", self.name)
            return

        self.async_set_updated_data(new_data)

    async def async_shutdown(self) -> None:
        """Shutdown the coordinator and stop listening."""
        await self.device.stop_listen_notifications()
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._listener_task
        self._listener_task = None
        await super().async_shutdown()

    def _start_listener(self) -> None:
        """Start the push notification listener if it is not running."""
        if self.listener_running:
            return
        self._listener_task = self.config_entry.async_create_background_task(
            self.hass,
            self.device.listen_notifications(self._handle_notification),
            name=f"{DOMAIN} notifications {self.name}",
        )

    async def _async_update_data(self) -> SongpalState:
        """Fetch all information from the Songpal device."""
        try:
            async with asyncio.timeout(30):
                return await self._async_fetch_data()
        except TimeoutError as ex:
            raise UpdateFailed(f"Timed out communicating with {self.name}") from ex
        except SongpalException as ex:
            raise UpdateFailed(f"Error communicating with {self.name}: {ex}") from ex

    async def _async_fetch_data(self) -> SongpalState:
        """Fetch all information from the Songpal device."""
        await self.device.get_supported_methods()
        self._start_listener()

        if self._settings_tree_stale:
            settings_tree = await self.device.get_settings()
            definitions, skipped = flatten_settings(settings_tree)
            known_ids = {setting.titleTextID for setting in self.settings_definitions}
            new_ids = {setting.titleTextID for setting in definitions} - known_ids
            if known_ids and new_ids:
                _LOGGER.info(
                    "[%s] New settings appeared (%s); reload the integration "
                    "to create entities for them",
                    self.name,
                    ", ".join(sorted(new_ids)),
                )
            self.settings_definitions = definitions
            self.skipped_settings = skipped
            self._settings_tree_stale = False

        all_settings = await self._async_fetch_settings()

        all_volumes = await self.device.get_volume_information()
        if len(all_volumes) != 1:
            # Multi-zone devices report one volume control per zone. Picking
            # one silently would control the wrong zone, so fail loudly
            # instead; support needs a device to test against.
            raise UpdateFailed(
                f"Expected a single volume control, found {len(all_volumes)}; "
                "multi-zone devices are not supported yet"
            )

        play_info_list = await self.device.get_play_info()

        return SongpalState(
            system_information=await self.device.get_system_info(),
            interface_info=await self.device.get_interface_information(),
            power=await self.device.get_power(),
            settings=all_settings,
            sw_update_info=await self.device.get_update_info(),
            volume=all_volumes[0],
            inputs=await self.device.get_inputs(),
            playing_content=play_info_list[0] if play_info_list else None,
            fallback_unique_id=hashlib.sha256(
                self.device.endpoint.encode()
            ).hexdigest(),
        )

    async def _async_fetch_settings(self) -> dict[str, Setting]:
        """Fetch the current value of every entity-backed setting."""
        results = await asyncio.gather(
            *(setting.get_value(self.device) for setting in self.settings_definitions),
            return_exceptions=True,
        )

        all_settings: dict[str, Setting] = {}
        for definition, result in zip(self.settings_definitions, results, strict=True):
            if isinstance(result, BaseException):
                if definition.titleTextID not in self._failed_settings:
                    self._failed_settings.add(definition.titleTextID)
                    _LOGGER.warning(
                        "[%s] Could not fetch setting %s: %s",
                        self.name,
                        definition.titleTextID,
                        result,
                    )
                continue
            self._failed_settings.discard(definition.titleTextID)

            # Normalize boolean settings reported as an on/off enum, so they
            # become switches. This runs before platforms are set up, and
            # the definition is updated to match.
            if result.type == "enumTarget":
                possible_values = {
                    candidate.value
                    for candidate in result.candidate
                    if candidate.isAvailable
                }
                if possible_values == {"on", "off"}:
                    result.type = "booleanTarget"
                    definition.type = "booleanTarget"

            all_settings[result.titleTextID] = result

        return all_settings
