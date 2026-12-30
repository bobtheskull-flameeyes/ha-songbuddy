"""Diagnostics support for the Songbuddy integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant

from .const import CONF_ENDPOINT, CONF_SERIAL_NUMBER
from .coordinator import SongpalConfigEntry

# Diagnostics are posted in public issues. The endpoint reveals the local
# network layout, and serial numbers and MAC addresses identify the device,
# so none of them leave the house.
TO_REDACT = {
    CONF_ENDPOINT,
    CONF_NAME,
    CONF_SERIAL_NUMBER,
    "bdAddr",
    "bleID",
    "bssid",
    "macAddr",
    "output",
    "serialNumber",
    "ssid",
    "uri",
    "wirelessMacAddr",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SongpalConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data

    diagnostics: dict[str, Any] = {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "notification_listener_running": coordinator.listener_running,
        "settings_definitions": [
            {
                "titleTextID": setting.titleTextID,
                "type": setting.type,
                "target": setting.apiMapping.target if setting.apiMapping else None,
                "service": setting.apiMapping.service if setting.apiMapping else None,
            }
            for setting in coordinator.settings_definitions
        ],
        "skipped_settings": coordinator.skipped_settings,
    }

    if data is not None:
        diagnostics["device"] = async_redact_data(
            {
                "model": data.interface_info.modelName,
                "product_category": data.interface_info.productCategory,
                "interface_version": data.interface_info.interfaceVersion,
                "firmware_version": data.system_information.version,
                "serialNumber": data.system_information.serialNumber,
                "macAddr": data.system_information.macAddr,
                "wirelessMacAddr": data.system_information.wirelessMacAddr,
                "power": data.power.status,
                "volume": {
                    "volume": data.volume.volume,
                    "minVolume": data.volume.minVolume,
                    "maxVolume": data.volume.maxVolume,
                    "step": data.volume.step,
                    "mute": data.volume.mute,
                    "output": data.volume.output,
                },
                "inputs": [
                    {"title": input_.title, "uri": input_.uri, "active": input_.active}
                    for input_ in data.inputs
                ],
                "settings": {
                    title_text_id: {
                        "type": setting.type,
                        "target": setting.target,
                        "currentValue": setting.currentValue,
                        "isAvailable": setting.isAvailable,
                        "candidates": [
                            {
                                "value": candidate.value,
                                "isAvailable": candidate.isAvailable,
                            }
                            for candidate in setting.candidate
                        ],
                    }
                    for title_text_id, setting in sorted(data.settings.items())
                },
                "sw_update": {
                    "isUpdatable": data.sw_update_info.isUpdatable,
                    "updatableVersion": (
                        data.sw_update_info.swInfo.updatableVersion
                        if data.sw_update_info.swInfo
                        else None
                    ),
                },
            },
            TO_REDACT,
        )

    return diagnostics
