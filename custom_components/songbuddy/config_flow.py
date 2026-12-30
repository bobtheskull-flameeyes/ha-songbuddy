"""Config flow for the Songbuddy integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import Any, override
from urllib.parse import urlparse

import probatio
from songpal import Device, SongpalException

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.ssdp import (
    ATTR_UPNP_FRIENDLY_NAME,
    ATTR_UPNP_UDN,
    SsdpServiceInfo,
)

from .const import CONF_ENDPOINT, CONF_SERIAL_NUMBER, DOMAIN

_LOGGER = logging.getLogger(__name__)

ENDPOINT_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENDPOINT): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL)
        )
    }
)


@dataclass
class SongpalConfig:
    """Device configuration collected by the flow."""

    name: str
    host: str | None
    endpoint: str
    serial_number: str | None = None


async def _async_validate_endpoint(endpoint: str) -> SongpalConfig:
    """Connect to a device and return what the flow needs from it.

    Raises SongpalException or TimeoutError if the device cannot be reached
    or does not answer like a Songpal device.
    """
    device = Device(endpoint)
    async with asyncio.timeout(10):
        await device.get_supported_methods()
        interface_info = await device.get_interface_information()
        system_info = await device.get_system_info()
    return SongpalConfig(
        name=interface_info.modelName,
        host=urlparse(endpoint).hostname,
        endpoint=endpoint,
        serial_number=system_info.serialNumber or None,
    )


class SongpalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Songpal configuration flow."""

    VERSION = 1

    conf: SongpalConfig

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initiated by the user."""
        errors: dict[str, str] = {}
        if user_input is not None:
            endpoint = user_input[CONF_ENDPOINT].strip()
            if not urlparse(endpoint).hostname:
                errors["base"] = "invalid_endpoint"
            else:
                try:
                    self.conf = await _async_validate_endpoint(endpoint)
                except (SongpalException, TimeoutError) as ex:
                    _LOGGER.debug("Connection failed: %s", ex)
                    errors["base"] = "cannot_connect"
                else:
                    return await self.async_step_init(user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                ENDPOINT_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the confirmation step shared by all discovery paths."""
        # Check if already configured, by endpoint. The unique ID differs by
        # path (SSDP UDN versus endpoint, inherited from Core), so this is
        # what stops the same device being added twice across paths.
        self._async_abort_entries_match({CONF_ENDPOINT: self.conf.endpoint})
        if user_input is None:
            return self.async_show_form(
                step_id="init",
                description_placeholders={
                    "name": self.conf.name,
                    "host": self.conf.host or "",
                },
            )

        if self.conf.serial_number is None:
            # Discovery does not connect to the device; test the connection
            # before creating the entry, and learn the serial number for
            # later reconfiguration checks.
            try:
                validated = await _async_validate_endpoint(self.conf.endpoint)
            except (SongpalException, TimeoutError) as ex:
                _LOGGER.debug("Connection failed: %s", ex)
                return self.async_show_form(
                    step_id="init",
                    description_placeholders={
                        "name": self.conf.name,
                        "host": self.conf.host or "",
                    },
                    errors={"base": "cannot_connect"},
                )
            self.conf.serial_number = validated.serial_number

        if self.unique_id is None:
            await self.async_set_unique_id(self.conf.endpoint)
        self._abort_if_unique_id_configured()

        data: dict[str, Any] = {
            CONF_NAME: self.conf.name,
            CONF_ENDPOINT: self.conf.endpoint,
        }
        if self.conf.serial_number:
            data[CONF_SERIAL_NUMBER] = self.conf.serial_number
        return self.async_create_entry(title=self.conf.name, data=data)

    @override
    async def async_step_ssdp(
        self, discovery_info: SsdpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a discovered Songpal device."""
        _LOGGER.debug("Discovered: %s", discovery_info)

        try:
            friendly_name = discovery_info.upnp[ATTR_UPNP_FRIENDLY_NAME]
            scalarweb_info = discovery_info.upnp["X_ScalarWebAPI_DeviceInfo"]
            endpoint = scalarweb_info["X_ScalarWebAPI_BaseURL"]
            service_types = scalarweb_info["X_ScalarWebAPI_ServiceList"][
                "X_ScalarWebAPI_ServiceType"
            ]
        except KeyError, TypeError:
            return self.async_abort(reason="not_songpal_device")

        if isinstance(service_types, str):
            service_types = [service_types]

        # Ignore Bravia TVs: they speak ScalarWebAPI but are not Songpal
        # audio devices, and the bravia integration handles them.
        if "videoScreen" in service_types or "video" in service_types:
            return self.async_abort(reason="not_songpal_device")

        hostname = urlparse(discovery_info.ssdp_location).hostname
        if not hostname or not endpoint:
            return self.async_abort(reason="not_songpal_device")

        await self.async_set_unique_id(discovery_info.upnp[ATTR_UPNP_UDN])
        # If this device is already set up and its address changed, update
        # the entry (and reload it) instead of asking again.
        self._abort_if_unique_id_configured(updates={CONF_ENDPOINT: endpoint})

        self.context["title_placeholders"] = {
            "name": friendly_name,
            "host": hostname,
        }
        self.conf = SongpalConfig(name=friendly_name, host=hostname, endpoint=endpoint)
        return await self.async_step_init()

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a config entry from YAML."""
        endpoint = import_data[CONF_ENDPOINT]
        self._async_abort_entries_match({CONF_ENDPOINT: endpoint})

        try:
            self.conf = await _async_validate_endpoint(endpoint)
        except (SongpalException, TimeoutError) as ex:
            _LOGGER.error("Import from YAML configuration failed: %s", ex)
            return self.async_abort(reason="cannot_connect")

        if name := import_data.get(CONF_NAME):
            self.conf.name = name
        return await self.async_step_init(import_data)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguring an existing entry, for example a new address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            endpoint = user_input[CONF_ENDPOINT].strip()
            if not urlparse(endpoint).hostname:
                errors["base"] = "invalid_endpoint"
            else:
                try:
                    validated = await _async_validate_endpoint(endpoint)
                except (SongpalException, TimeoutError) as ex:
                    _LOGGER.debug("Connection failed: %s", ex)
                    errors["base"] = "cannot_connect"
                else:
                    known_serial = entry.data.get(CONF_SERIAL_NUMBER)
                    if (
                        known_serial
                        and validated.serial_number
                        and validated.serial_number != known_serial
                    ):
                        errors["base"] = "wrong_device"
                    else:
                        self._async_abort_entries_match({CONF_ENDPOINT: endpoint})
                        data_updates: dict[str, Any] = {
                            CONF_ENDPOINT: endpoint,
                            CONF_NAME: validated.name,
                        }
                        if validated.serial_number:
                            data_updates[CONF_SERIAL_NUMBER] = validated.serial_number
                        return self.async_update_reload_and_abort(
                            entry, data_updates=data_updates
                        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                ENDPOINT_SCHEMA,
                user_input or {CONF_ENDPOINT: entry.data[CONF_ENDPOINT]},
            ),
            errors=errors,
        )
