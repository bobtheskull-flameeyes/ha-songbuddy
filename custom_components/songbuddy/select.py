"""Select platform for Songpal devices."""

from __future__ import annotations

from songpal.containers import SettingsEntry

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalSettingEntity

# The coordinator fetches state centrally; actions are serialized so the
# device only ever handles one command at a time.
PARALLEL_UPDATES = 1

# Setting targets handled by the media player entity, so they are not
# duplicated as selects. This matches on the API target, not the
# titleTextID: the sound-field setting's titleTextID is model-dependent
# (for example "sound-equalizer-list"), its target is always "soundField".
MEDIA_PLAYER_TARGETS = frozenset({"soundField"})


def is_select_setting(setting: SettingsEntry) -> bool:
    """Return whether a setting definition becomes a select entity."""
    if setting.type != "enumTarget":
        return False
    mapping = setting.apiMapping
    return mapping is None or mapping.target not in MEDIA_PLAYER_TARGETS


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Songpal select entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        SongpalSelectEntity(coordinator, setting)
        for setting in coordinator.settings_definitions
        if is_select_setting(setting)
    )


class SongpalSelectEntity(SongpalSettingEntity, SelectEntity):
    """Representation of a Songpal enum setting as a select entity."""

    def __init__(self, coordinator: SongpalCoordinator, setting: SettingsEntry) -> None:
        """Initialize the Songpal select entity."""
        super().__init__(coordinator, setting)

    @property
    def options(self) -> list[str]:
        """Return the list of available options."""
        # Candidate titles are device-provided and can repeat; a select
        # entity's options must be unique.
        return list(
            dict.fromkeys(
                candidate.title
                for candidate in self.candidates
                if candidate.isAvailable and candidate.title
            )
        )

    @property
    def current_option(self) -> str | None:
        """Return the currently selected option."""
        for candidate in self.candidates:
            if candidate.value == self._current_value:
                # A state outside the options list is invalid, so an
                # unavailable current candidate reports as unknown.
                return candidate.title if candidate.title in self.options else None
        return None

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        for candidate in self.candidates:
            if candidate.isAvailable and candidate.title == option:
                await self.async_update_setting(candidate)
                return
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_option",
            translation_placeholders={
                "option": option,
                "setting": self._setting.titleTextID,
            },
        )
