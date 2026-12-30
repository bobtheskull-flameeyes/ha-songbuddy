"""Constants for the Songbuddy integration."""

from homeassistant.const import Platform

DOMAIN = "songbuddy"

CONF_ENDPOINT = "endpoint"
CONF_SERIAL_NUMBER = "serial_number"

ERROR_REQUEST_RETRY = 40000

PLATFORMS = (
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.UPDATE,
)
