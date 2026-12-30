"""Support for Songpal-enabled (Sony) media devices (Songbuddy)."""

from __future__ import annotations

import logging

from songpal import SongpalException
from songpal.containers import SettingCandidate

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, ERROR_REQUEST_RETRY
from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalEntity, async_call_device

_LOGGER = logging.getLogger(__name__)

# The coordinator fetches state centrally; actions are serialized so the
# device only ever handles one command at a time.
PARALLEL_UPDATES = 1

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
    def supported_features(self) -> MediaPlayerEntityFeature:
        """Return the supported features, based on what the device reports."""
        features = (
            MediaPlayerEntityFeature.VOLUME_SET
            | MediaPlayerEntityFeature.VOLUME_STEP
            | MediaPlayerEntityFeature.VOLUME_MUTE
            | MediaPlayerEntityFeature.TURN_ON
            | MediaPlayerEntityFeature.TURN_OFF
            | MediaPlayerEntityFeature.PAUSE
            | MediaPlayerEntityFeature.PLAY
            | MediaPlayerEntityFeature.STOP
            | MediaPlayerEntityFeature.NEXT_TRACK
            | MediaPlayerEntityFeature.PREVIOUS_TRACK
        )
        if self.coordinator.data.inputs:
            features |= MediaPlayerEntityFeature.SELECT_SOURCE
        if self._get_sound_modes():
            features |= MediaPlayerEntityFeature.SELECT_SOUND_MODE
        return features

    @property
    def state(self) -> MediaPlayerState | None:
        """Return current state."""
        if not self.coordinator.data.power.status:
            return MediaPlayerState.OFF

        playing_content = self.coordinator.data.playing_content
        if not playing_content or not playing_content.stateInfo:
            return MediaPlayerState.IDLE

        reported_state = playing_content.stateInfo.state
        if reported_state not in PLAYING_STATES_MAP:
            _LOGGER.debug(
                "[%s] Unknown reported state %s", self.coordinator.name, reported_state
            )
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
        if not volume.maxVolume:
            return None
        return volume.volume / volume.maxVolume

    @property
    def media_title(self) -> str | None:
        """Return title of currently playing media."""
        playing_content = self.coordinator.data.playing_content
        return playing_content.title if playing_content else None

    @property
    def media_album_name(self) -> str | None:
        """Return album name of currently playing media."""
        playing_content = self.coordinator.data.playing_content
        return playing_content.albumName if playing_content else None

    @property
    def media_artist(self) -> str | None:
        """Return artist of currently playing media."""
        playing_content = self.coordinator.data.playing_content
        return playing_content.artist if playing_content else None

    @property
    def media_duration(self) -> int | None:
        """Return duration in seconds of currently playing media."""
        playing_content = self.coordinator.data.playing_content
        if playing_content and playing_content.durationMsec is not None:
            return playing_content.durationMsec // 1000
        return None

    @property
    def media_image_url(self) -> str | None:
        """Return URL of the currently playing media image."""
        playing_content = self.coordinator.data.playing_content
        if playing_content and playing_content.content:
            return playing_content.content.thumbnailUrl
        return None

    @property
    def source(self) -> str | None:
        """Return currently active source."""
        playing_content = self.coordinator.data.playing_content
        if not playing_content:
            return None
        for input_ in self.coordinator.data.inputs:
            if input_.uri == playing_content.source:
                return input_.title
        return None

    @property
    def source_list(self) -> list[str]:
        """Return list of available sources."""
        return list(
            dict.fromkeys(
                input_.title for input_ in self.coordinator.data.inputs if input_.title
            )
        )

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
        return list(dict.fromkeys(mode.title for mode in sound_modes.values()))

    def _get_sound_modes(self) -> dict[str, SettingCandidate]:
        """Get available sound modes from settings."""
        for setting in self.coordinator.data.settings.values():
            if setting.target == "soundField":
                return {
                    candidate.value: candidate
                    for candidate in setting.candidate
                    if candidate.isAvailable
                }
        return {}

    def _get_active_sound_mode(self) -> str | None:
        """Get currently active sound mode value."""
        for setting in self.coordinator.data.settings.values():
            if setting.target == "soundField":
                return setting.currentValue
        return None

    async def _async_set_volume(self, target_volume: int) -> None:
        """Set the volume, clamped to the range the device reports."""
        volume = self.coordinator.data.volume
        clamped = max(volume.minVolume or 0, min(volume.maxVolume, target_volume))
        _LOGGER.debug("Setting volume to %s", clamped)
        await async_call_device("set the volume", lambda: volume.set_volume(clamped))

    async def async_set_volume_level(self, volume: float) -> None:
        """Set volume level."""
        max_volume = self.coordinator.data.volume.maxVolume
        await self._async_set_volume(round(volume * max_volume))

    async def async_volume_up(self) -> None:
        """Increase volume."""
        volume = self.coordinator.data.volume
        await self._async_set_volume(volume.volume + (volume.step or 1))

    async def async_volume_down(self) -> None:
        """Decrease volume."""
        volume = self.coordinator.data.volume
        await self._async_set_volume(volume.volume - (volume.step or 1))

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute the device."""
        _LOGGER.debug("Set mute: %s", mute)
        await async_call_device(
            "set mute", lambda: self.coordinator.data.volume.set_mute(mute)
        )

    async def async_select_source(self, source: str) -> None:
        """Select input source."""
        for input_ in self.coordinator.data.inputs:
            if input_.title == source:
                await async_call_device(f"select source {source}", input_.activate)
                return
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_source",
            translation_placeholders={"source": source},
        )

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        """Select sound mode."""
        for mode in self._get_sound_modes().values():
            if mode.title == sound_mode:
                await async_call_device(
                    f"select sound mode {sound_mode}",
                    lambda value=mode.value: self.coordinator.device.set_sound_settings(
                        "soundField", value
                    ),
                )
                return
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_sound_mode",
            translation_placeholders={"sound_mode": sound_mode},
        )

    async def _async_set_power(self, turn_on: bool) -> None:
        """Turn the device on or off."""
        try:
            await self.coordinator.device.set_power(turn_on)
        except SongpalException as ex:
            if ex.code == ERROR_REQUEST_RETRY:
                _LOGGER.debug(
                    "Swallowing %s, device might already be in the desired state", ex
                )
                return
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="communication_error",
                translation_placeholders={
                    "action": "turn on" if turn_on else "turn off",
                    "error": str(ex),
                },
            ) from ex

    async def async_turn_on(self) -> None:
        """Turn the device on."""
        await self._async_set_power(True)

    async def async_turn_off(self) -> None:
        """Turn the device off."""
        await self._async_set_power(False)

    async def _async_av_content(self, method: str, description: str) -> None:
        """Call an avContent playback method."""
        services = self.coordinator.device.services.get("avContent", {})
        if method not in services:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="playback_not_supported",
                translation_placeholders={"action": description},
            )
        await async_call_device(description, lambda: services[method]({}))

    async def async_media_play_pause(self) -> None:
        """Toggle play/pause.

        The device API only offers pausePlayingContent, which toggles, so
        play and pause below guard on the current state instead of calling
        it unconditionally (which would pause a playing device on "play").
        """
        await self._async_av_content("pausePlayingContent", "toggle play/pause")

    async def async_media_play(self) -> None:
        """Play media."""
        if self.state is not MediaPlayerState.PLAYING:
            await self.async_media_play_pause()

    async def async_media_pause(self) -> None:
        """Pause media."""
        if self.state is MediaPlayerState.PLAYING:
            await self.async_media_play_pause()

    async def async_media_stop(self) -> None:
        """Stop media."""
        await self._async_av_content("stopPlayingContent", "stop playback")

    async def async_media_next_track(self) -> None:
        """Skip to next track."""
        await self._async_av_content("setPlayNextContent", "skip to the next track")

    async def async_media_previous_track(self) -> None:
        """Skip to previous track."""
        await self._async_av_content(
            "setPlayPreviousContent", "skip to the previous track"
        )
