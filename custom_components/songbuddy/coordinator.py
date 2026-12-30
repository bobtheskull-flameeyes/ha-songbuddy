"""DataUpdateCoordinator for Songpal devices."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging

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
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Setting title text ID to exclude (shown in update entity instead)
TITLE_TEXTID_VERSION = "versioninfo-version"

type SongpalConfigEntry = ConfigEntry[SongpalCoordinator]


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

    @property
    def unique_id(self) -> str:
        """Return a unique ID for the device.

        If present, use the serialNumber. If not, use the MAC address,
        either wired or wireless.
        """
        return (
            self.system_information.serialNumber
            or self.system_information.macAddr
            or self.system_information.wirelessMacAddr
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return the common device information of the Songpal device."""
        connections: set[tuple[str, str]] = set()

        if self.system_information.macAddr:
            connections.add((CONNECTION_NETWORK_MAC, self.system_information.macAddr))
        if self.system_information.wirelessMacAddr:
            connections.add(
                (CONNECTION_NETWORK_MAC, self.system_information.wirelessMacAddr)
            )

        return DeviceInfo(
            connections=connections,
            identifiers={(DOMAIN, self.unique_id)},
            manufacturer="Sony Corporation",
            model=self.interface_info.modelName,
            name=self.interface_info.modelName,
            sw_version=self.system_information.version,
        )


class SongpalCoordinator(DataUpdateCoordinator[SongpalState]):
    """Coordinator for a Songpal device."""

    config_entry: SongpalConfigEntry
    settings_definitions: list[SettingsEntry]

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
        self._listener_task: asyncio.Task[None] | None = None

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=name,
            update_interval=timedelta(seconds=45),
        )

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
                _LOGGER.warning(
                    "[%s] Received change for unknown setting %s",
                    self.name,
                    change.titleTextID,
                )
                return

            new_setting.currentValue = change.currentValue
            if change.isAvailable is not None:
                new_setting.isAvailable = change.isAvailable

            if new_setting.type != change.type:
                _LOGGER.warning(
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
            # Volume notification lacks min/max/step; update changed values only
            new_data.volume.volume = change.volume
            new_data.volume.output = change.output
            # Volume keeps mute as string, VolumeChange converts on creation
            new_data.volume.mute = "on" if change.mute else "off"
            # Set is_muted directly to handle both real objects and mocks
            new_data.volume.is_muted = change.mute
        elif isinstance(change, ContentChange):
            new_data.playing_content = change
            # Update input active state based on content change
            if change.is_input:
                for inp in new_data.inputs:
                    inp.active = inp.uri == change.uri
        elif isinstance(change, ConnectChange):
            # Connection dropped, request refresh to reconnect
            _LOGGER.warning("[%s] Disconnected: %r", self.name, change.exception)
            await self.async_request_refresh()
            return
        else:
            _LOGGER.debug("[%s] Unknown notification type", self.name)
            return

        self.async_set_updated_data(new_data)

    async def async_request_refresh(self) -> None:
        """Stop listeners and request a refresh."""
        _LOGGER.debug("[%s] Stopping listeners for refresh", self.name)
        await self.device.stop_listen_notifications()
        await super().async_request_refresh()

    async def async_shutdown(self) -> None:
        """Shutdown the coordinator and stop listening."""
        await self.device.stop_listen_notifications()
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
        await super().async_shutdown()

    async def _async_update_data(self) -> SongpalState:
        """Fetch all information from the Songpal device."""
        try:
            async with asyncio.timeout(10):
                await self.device.get_supported_methods()
        except (SongpalException, TimeoutError) as ex:
            _LOGGER.warning("[%s] Unable to connect", self.device.endpoint)
            _LOGGER.debug("Unable to get methods from songpal", exc_info=True)
            if isinstance(ex, TimeoutError):
                raise
            raise UpdateFailed(str(ex)) from ex

        # Start notification listener if not running
        if not self._listener_task or self._listener_task.done():
            self._listener_task = self.hass.loop.create_task(
                self.device.listen_notifications(self._handle_notification)
            )

        # Fetch settings definitions once (values change but structure doesn't)
        if not self.settings_definitions:
            settings_tree = await self.device.get_settings()
            _LOGGER.debug("[%s] Retrieved settings tree: %r", self.name, settings_tree)

            def _append_settings(entry: SettingsEntry) -> None:
                if entry.is_directory:
                    # Ignore initial settings - they shouldn't be changed
                    if entry.usage == "initialSetting":
                        return
                    for sub_entry in entry.settings or []:
                        _append_settings(sub_entry)
                else:
                    self.settings_definitions.append(entry)

            for entry in settings_tree:
                # Ignore nullTarget entries
                if entry.type == "nullTarget":
                    continue
                # Exclude version info (shown in update entity)
                if entry.titleTextID == TITLE_TEXTID_VERSION:
                    continue
                _append_settings(entry)

        # Fetch all settings values
        all_settings: dict[str, Setting] = {}
        settings_fetchers = [
            setting.get_value(self.device) for setting in self.settings_definitions
        ]
        settings_fetched = await asyncio.gather(
            *settings_fetchers, return_exceptions=True
        )

        for result in settings_fetched:
            if isinstance(result, BaseException):
                _LOGGER.warning(
                    "[%s] Exception while fetching settings: %s", self.name, result
                )
                continue

            if result.titleTextID in all_settings:
                _LOGGER.warning(
                    "[%s] Duplicate setting retrieved for %s",
                    self.name,
                    result.titleTextID,
                )

            # Normalize boolean settings reported as enum with {on, off} values
            if result.type == "enumTarget":
                possible_values = {
                    candidate.value
                    for candidate in result.candidate
                    if candidate.isAvailable
                }
                if possible_values == {"on", "off"}:
                    result.type = "booleanTarget"
                    # Update the definition as well
                    for setting in self.settings_definitions:
                        if setting.titleTextID == result.titleTextID:
                            setting.type = "booleanTarget"

            all_settings[result.titleTextID] = result

        # Get volume information
        all_volumes = await self.device.get_volume_information()
        if len(all_volumes) > 1:
            raise ConfigEntryNotReady(
                f"Multiple volume controls found (unsupported): {all_volumes!r}"
            )

        play_info_list = await self.device.get_play_info()
        play_info = play_info_list[0] if play_info_list else None

        return SongpalState(
            system_information=await self.device.get_system_info(),
            interface_info=await self.device.get_interface_information(),
            power=await self.device.get_power(),
            settings=all_settings,
            sw_update_info=await self.device.get_update_info(),
            volume=all_volumes[0],
            inputs=await self.device.get_inputs(),
            playing_content=play_info,
        )
