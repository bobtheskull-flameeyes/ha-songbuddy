"""Number platform for Songpal devices."""

from __future__ import annotations

from songpal.containers import SettingsEntry

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SongpalConfigEntry, SongpalCoordinator
from .entity import SongpalSettingEntity

# The coordinator fetches state centrally; actions are serialized so the
# device only ever handles one command at a time.
PARALLEL_UPDATES = 1


def _as_float(value: object) -> float | None:
    """Return a candidate bound as a float, or None if it is not numeric."""
    try:
        return float(value)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SongpalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Songpal number entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        SongpalNumberEntity(coordinator, setting)
        for setting in coordinator.settings_definitions
        if setting.type in {"integerTarget", "doubleNumberTarget"}
    )


class SongpalNumberEntity(SongpalSettingEntity, NumberEntity):
    """Representation of a Songpal numeric setting as a number entity."""

    def __init__(self, coordinator: SongpalCoordinator, setting: SettingsEntry) -> None:
        """Initialize the Songpal number entity."""
        super().__init__(coordinator, setting)
        # The device hints at slider-style settings (for example EQ bands)
        # through deviceUIInfo; everything else keeps the automatic mode,
        # which avoids a slider for wide ranges such as A/V sync.
        if setting.deviceUIInfo and "slider" in setting.deviceUIInfo.lower():
            self._attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return _as_float(self._current_value)

    @property
    def native_min_value(self) -> float:
        """Return the minimum value."""
        if self.candidates:
            minimum = _as_float(self.candidates[0].min)
            if minimum is not None:
                return minimum
        return 0.0

    @property
    def native_max_value(self) -> float:
        """Return the maximum value."""
        if self.candidates:
            maximum = _as_float(self.candidates[0].max)
            if maximum is not None:
                return maximum
        return 100.0

    @property
    def native_step(self) -> float:
        """Return the step size."""
        if self.candidates:
            step = _as_float(self.candidates[0].step)
            if step is not None and step > 0:
                return step
        return 1.0

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""
        if self._setting.type == "integerTarget":
            normalized_value = str(int(value))
        else:
            normalized_value = str(value)
        await self.async_update_setting(normalized_value)
