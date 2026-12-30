"""The Songbuddy integration."""

import asyncio
from typing import Any

import probatio
from songpal import Device

from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import CONF_NAME
from homeassistant.core import DOMAIN as HOMEASSISTANT_DOMAIN, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .const import CONF_ENDPOINT, DOMAIN, PLATFORMS
from .coordinator import SongpalConfigEntry, SongpalCoordinator

SONGPAL_CONFIG_SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_NAME): cv.string,
        probatio.Required(CONF_ENDPOINT): cv.string,
    }
)

CONFIG_SCHEMA = probatio.Schema(
    {
        probatio.Optional(DOMAIN): probatio.All(
            probatio.EnsureList(), [SONGPAL_CONFIG_SCHEMA]
        )
    },
    extra=probatio.ALLOW_EXTRA,
)

INTEGRATION_TITLE = "Songbuddy"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up Songbuddy from YAML, importing it into config entries.

    Songbuddy registers no actions of its own: every device setting is an
    entity, and the media player covers sound mode and source. The
    set_sound_setting action inherited from Core Songpal was removed in
    0.3.0 as a compatibility remnant.
    """
    if (conf := config.get(DOMAIN)) is None:
        return True
    hass.async_create_task(_async_import_yaml(hass, conf))
    return True


async def _async_import_yaml(
    hass: HomeAssistant, import_data: list[dict[str, Any]]
) -> None:
    """Import the YAML devices into config entries."""
    # Eager tasks register the import flows before setup waits for them.
    results = await asyncio.gather(
        *(
            hass.async_create_task(
                hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": SOURCE_IMPORT}, data=data
                )
            )
            for data in import_data
        )
    )
    failed_reasons = {
        result["reason"]
        for result in results
        if result["type"] is FlowResultType.ABORT
        and result["reason"] != "already_configured"
    }
    for reason in failed_reasons:
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"deprecated_yaml_import_issue_{reason}",
            breaks_in_ha_version="2027.6.0",
            is_fixable=False,
            issue_domain=DOMAIN,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"deprecated_yaml_import_issue_{reason}",
            translation_placeholders={
                "domain": DOMAIN,
                "integration_title": INTEGRATION_TITLE,
            },
        )
    # The shared issue tells users to remove all YAML, which would drop failed devices.
    if failed_reasons:
        return

    ir.async_create_issue(
        hass,
        HOMEASSISTANT_DOMAIN,
        f"deprecated_yaml_{DOMAIN}",
        breaks_in_ha_version="2027.6.0",
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.WARNING,
        translation_key="deprecated_yaml",
        translation_placeholders={
            "domain": DOMAIN,
            "integration_title": INTEGRATION_TITLE,
        },
    )


async def async_setup_entry(hass: HomeAssistant, entry: SongpalConfigEntry) -> bool:
    """Set up Songbuddy from a config entry."""
    device = Device(entry.data[CONF_ENDPOINT])
    coordinator = SongpalCoordinator(
        hass, entry, entry.data.get(CONF_NAME) or entry.title, device
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SongpalConfigEntry) -> bool:
    """Unload a Songbuddy config entry."""
    # Unload the platforms first: if that fails, the coordinator (and its
    # notification listener) must keep running for the entities that are
    # still loaded.
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
    return unload_ok
