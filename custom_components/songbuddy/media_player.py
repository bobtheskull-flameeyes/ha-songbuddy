"""Support for Songpal-enabled (Sony) media devices (Songbuddy)."""

from __future__ import annotations

import logging
from typing import Any

from songpal import SongpalException

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ERROR_REQUEST_RETRY
from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalEntity

_LOGGER = logging.getLogger(__name__)


PLAYING_STATES_MAP: dict[str, MediaPlayerState] = {
    "PLAYING": MediaPlayerState.PLAYING,
    "STOPPED": MediaPlayerState.IDLE,
    "PAUSED": MediaPlayerState.PAUSED,
}

DEVICE_CLASS_MAP: dict[str, MediaPlayerDeviceClass] = {
    "tv": MediaPlayerDeviceClass.TV,
    "internetTV": MediaPlayerDeviceClass.TV,
    "homeTheaterSystem": MediaPlayerDeviceClass.RECEIVER,
    "personalAudio": MediaPlayerDeviceClass.SPEAKER,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up songpal media player from a config entry."""
    coordinator = entry.runtime_data

    async_add_entities([SongpalMediaPlayer(coordinator)])


class SongpalMediaPlayer(SongpalEntity, MediaPlayerEntity):
    """Representation of a Songpal media player."""

    _attr_supported_features = (
        MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.SELECT_SOUND_MODE
        | MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
    )
    _attr_name = None

    def __init__(self, coordinator: SongpalCoordinator) -> None:
        """Initialize the Songpal media player."""
        super().__init__(coordinator)
        self._attr_unique_id = coordinator.data.unique_id
        self._attr_device_class = DEVICE_CLASS_MAP.get(
            coordinator.data.interface_info.productCategory,
            MediaPlayerDeviceClass.RECEIVER,
        )

    @property
    def state(self) -> MediaPlayerState | None:
        """Return current state."""
        if not self.coordinator.data.power.status:
            return MediaPlayerState.OFF

        playing_content = self.coordinator.data.playing_content
        if not playing_content:
            return MediaPlayerState.IDLE

        state_info = playing_content.stateInfo
        if not state_info:
            return MediaPlayerState.IDLE

        reported_state = state_info.state
        if reported_state not in PLAYING_STATES_MAP:
            _LOGGER.warning("[%s] Unknown reported state %s", self.name, reported_state)
            return None

        return PLAYING_STATES_MAP[reported_state]

    @property
    def is_volume_muted(self) -> bool:
        """Return whether volume is muted."""
        return self.coordinator.data.volume.is_muted

    @property
    def volume_level(self) -> float | None:
        """Return volume level as float between 0 and 1."""
        volume = self.coordinator.data.volume
        if volume.maxVolume == 0:
            return None
        return volume.volume / volume.maxVolume

    @property
    def media_title(self) -> str | None:
        """Return title of currently playing media."""
        if not self.coordinator.data.playing_content:
            return None
        return self.coordinator.data.playing_content.title

    @property
    def media_album_name(self) -> str | None:
        """Return album name of currently playing media."""
        if not self.coordinator.data.playing_content:
            return None
        return self.coordinator.data.playing_content.albumName

    @property
    def media_artist(self) -> str | None:
        """Return artist of currently playing media."""
        if not self.coordinator.data.playing_content:
            return None
        return self.coordinator.data.playing_content.artist

    @property
    def media_duration(self) -> int | None:
        """Return duration in seconds of currently playing media."""
        if not self.coordinator.data.playing_content:
            return None
        duration_msec = self.coordinator.data.playing_content.durationMsec
        if duration_msec is not None:
            return duration_msec // 1000
        return None

    @property
    def media_image_url(self) -> str | None:
        """Return URL of the currently playing media image."""
        if not self.coordinator.data.playing_content:
            return None
        content = self.coordinator.data.playing_content.content
        if content:
            return content.thumbnailUrl
        return None

    @property
    def source(self) -> str | None:
        """Return currently active source."""
        if not self.coordinator.data.playing_content:
            return None
        playing_source = self.coordinator.data.playing_content.source
        for input_ in self.coordinator.data.inputs:
            if input_.uri == playing_source:
                return input_.title
        return None

    @property
    def source_list(self) -> list[str]:
        """Return list of available sources."""
        return [src.title for src in self.coordinator.data.inputs]

    @property
    def sound_mode(self) -> str | None:
        """Return currently active sound mode."""
        sound_modes = self._get_sound_modes()
        active_mode = self._get_active_sound_mode()
        if active_mode and active_mode in sound_modes:
            return sound_modes[active_mode].title
        return None

    @property
    def sound_mode_list(self) -> list[str] | None:
        """Return list of available sound modes."""
        sound_modes = self._get_sound_modes()
        if not sound_modes:
            return None
        return [mode.title for mode in sound_modes.values()]

    def _get_sound_modes(self) -> dict[str, Any]:
        """Get available sound modes from settings."""
        for setting in self.coordinator.data.settings.values():
            if setting.target == "soundField":
                modes = {}
                for candidate in setting.candidate:
                    if candidate.isAvailable:
                        modes[candidate.value] = candidate
                return modes
        return {}

    def _get_active_sound_mode(self) -> str | None:
        """Get currently active sound mode value."""
        for setting in self.coordinator.data.settings.values():
            if setting.target == "soundField":
                return setting.currentValue
        return None

    async def async_set_volume_level(self, volume: float) -> None:
        """Set volume level."""
        max_volume = self.coordinator.data.volume.maxVolume
        target_volume = int(volume * max_volume)
        _LOGGER.debug("Setting volume to %s", target_volume)
        await self.coordinator.data.volume.set_volume(target_volume)

    async def async_volume_up(self) -> None:
        """Increase volume."""
        current = self.coordinator.data.volume.volume
        await self.coordinator.data.volume.set_volume(current + 1)

    async def async_volume_down(self) -> None:
        """Decrease volume."""
        current = self.coordinator.data.volume.volume
        await self.coordinator.data.volume.set_volume(current - 1)

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute the device."""
        _LOGGER.debug("Set mute: %s", mute)
        await self.coordinator.data.volume.set_mute(mute)

    async def async_select_source(self, source: str) -> None:
        """Select input source."""
        for input_ in self.coordinator.data.inputs:
            if input_.title == source:
                await input_.activate()
                return
        _LOGGER.error("Unable to find source: %s", source)

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        """Select sound mode."""
        sound_modes = self._get_sound_modes()
        for mode in sound_modes.values():
            if mode.title == sound_mode:
                await self.coordinator.device.set_sound_settings(
                    "soundField", mode.value
                )
                return
        _LOGGER.error("Unable to find sound mode: %s", sound_mode)

    async def async_turn_on(self) -> None:
        """Turn the device on."""
        try:
            await self.coordinator.device.set_power(True)
        except SongpalException as ex:
            if ex.code == ERROR_REQUEST_RETRY:
                _LOGGER.debug(
                    "Swallowing %s, device might already be in the desired state", ex
                )
                return
            raise

    async def async_turn_off(self) -> None:
        """Turn the device off."""
        try:
            await self.coordinator.device.set_power(False)
        except SongpalException as ex:
            if ex.code == ERROR_REQUEST_RETRY:
                _LOGGER.debug(
                    "Swallowing %s, device might already be in the desired state", ex
                )
                return
            raise

    async def async_set_sound_setting(self, name: str, value: str) -> None:
        """Change a setting on the device."""
        _LOGGER.debug("Calling set_sound_setting with %s: %s", name, value)
        await self.coordinator.device.set_sound_settings(name, value)

    async def async_media_play_pause(self) -> None:
        """Toggle play/pause."""
        await self.coordinator.device.services["avContent"]["pausePlayingContent"]({})

    async def async_media_play(self) -> None:
        """Play media."""
        await self.async_media_play_pause()

    async def async_media_pause(self) -> None:
        """Pause media."""
        await self.async_media_play_pause()

    async def async_media_stop(self) -> None:
        """Stop media."""
        await self.coordinator.device.services["avContent"]["stopPlayingContent"]({})

    async def async_media_next_track(self) -> None:
        """Skip to next track."""
        await self.coordinator.device.services["avContent"]["setPlayNextContent"]({})

    async def async_media_previous_track(self) -> None:
        """Skip to previous track."""
        await self.coordinator.device.services["avContent"]["setPlayPreviousContent"](
            {}
        )
