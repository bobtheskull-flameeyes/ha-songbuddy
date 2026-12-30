# Songbuddy for Home Assistant

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=bobtheskull-flameeyes&repository=ha-songbuddy&category=integration)

Songbuddy — a pun on Songpal, your buddy for Sony Songpal devices —
is a fork of Home Assistant Core's Sony Songpal integration, published as a
Marketplace custom repository so it can be maintained and released
independently of Core. It controls Sony Songpal ("Audio Control API")
devices such as soundbars, AV receivers and wireless speakers — developed
and tested against a Sony HT-A7000 soundbar.

> **Status: 0.2.0.** The maintainer's local custom version has been ported
> in: on top of the media player, Songbuddy exposes the device's settings
> as dedicated entities (see below), driven by a data-update coordinator
> with push notifications from the device.

## Why a fork?

- Core's Songpal integration exposes a media player only; the device API
  exposes many more settings ("knobs") that are useful in automations.
- Since 1 December 2026, Core no longer accepts new integrations and
  existing ones evolve on Core's schedule; a Marketplace fork can ship
  fixes and features as soon as they are ready.
- A distinct domain (`songbuddy`) avoids colliding with the Core
  integration, so both can be installed side by side during migration.


## Entities

Beyond the media player (power, volume/mute, source, sound mode,
play/pause/stop, next/previous track, now-playing metadata), Songbuddy
creates entities dynamically from the settings the device itself reports,
so the exact set depends on the model. On an HT-A7000 that includes:

- **Switches** for boolean settings, e.g. Immersive Audio Enhancement,
  Night, Voice, Network Standby, Bluetooth Standby and Auto Update.
- **Numbers** for numeric settings, e.g. Subwoofer Volume, Rear Speakers
  Volume and A/V Sync.
- **Selects** for enum settings, e.g. Sound Mode, Built-in Subwoofer
  Volume, Dual Mono, Repeat and Shuffle. (The sound-field setting stays
  on the media player as its sound mode and is not duplicated.)
- **Update** entity for firmware: installed/latest version, auto-update
  state, and install.

Setting entities are config-category entities; their names come from the
device. Boolean settings that some models report as on/off enums are
normalised to switches. The `songbuddy.set_sound_setting` entity service
(name/value) remains available for anything not exposed as an entity.

## Installation

Home Assistant 2026.11 or newer (Marketplace built in):

1. Open **Settings → Marketplace** in Home Assistant.
2. Use the badge above, or **Add from link** / custom repositories and add
   `bobtheskull-flameeyes/ha-songbuddy` as an **integration**.
   (Adding a custom repository needs an administrator account with a
   GitHub connection.)
3. Install **Songbuddy**, restart Home Assistant, then add it
   under **Settings → Devices & services**. SSDP discovery should find
   Songpal devices; manual setup asks for the API endpoint
   (typically `http://<device-ip>:10000/sony`).

Note: integrations that replace a Core integration are not accepted into
the Marketplace catalog, so this repository is distributed as a custom
repository rather than a catalog listing.

## Migration from Core / a local custom component

- The domain differs (`songbuddy` vs `songpal`), so entities get new
  entity IDs and unique IDs. Automations, dashboards and helpers that
  reference the old entities need updating; there is no automatic
  migration of the existing config entry.
- The service becomes `songbuddy.set_sound_setting`.
- Recommended path: install Songbuddy, add the device, update references,
  verify, then remove the old entry/custom component.

## Notes

- Enable the device's quick start-up / network standby mode if you want
  Home Assistant to turn it on.
- Volume control uses the device's (single) volume output; devices
  reporting multiple volume controls are not supported yet.
- Unique IDs are derived from the device serial/MAC plus the setting
  ID, so they differ from Core's even for the media player.

## Licence and attribution

Apache-2.0, as with Home Assistant Core. This fork is derived from the
Core `songpal` integration (original authors and code owners:
@rytilahti, @shenxn) and uses the
[python-songpal](https://github.com/rytilahti/python-songpal) library.
Not affiliated with Sony; "Sony" and "Songpal" are trademarks of their
respective owners.

## Maintenance and AI disclosure

Maintained by @bobtheskull-flameeyes on a best-effort basis; issues and
pull requests welcome. This repository was set up and is maintained with
AI assistance; changes are reviewed and tested before release.
