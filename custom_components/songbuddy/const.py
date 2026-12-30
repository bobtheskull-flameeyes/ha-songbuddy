"""Constants for the Songbuddy component."""

from homeassistant.const import Platform

DOMAIN = "songbuddy"

CONF_ENDPOINT = "endpoint"

ERROR_REQUEST_RETRY = 40000

PLATFORMS = [
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.UPDATE,
]
