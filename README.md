# Songbuddy for Home Assistant

Songbuddy (a pun on Songpal — your buddy for Sony Songpal devices) is


[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=bobtheskull-flameeyes&repository=ha-songbuddy&category=integration)

A fork of Home Assistant Core's Sony Songpal integration, published as a
Marketplace custom repository so it can be maintained and released
independently of Core. It controls Sony Songpal ("Audio Control API")
devices such as soundbars, AV receivers and wireless speakers — developed
and tested against a Sony HT-A7000 soundbar.

> **Status: early scaffold (0.1.1).** This release is the Core integration
> re-homed under a distinct domain (`songbuddy`) with Marketplace
> packaging. Additional entity platforms from the maintainer's local custom
> version (switches, numbers, selects and an update entity for sound
> settings such as night mode, voice enhancement, immersive audio, sound
> mode, subwoofer/rear volume and A/V sync) are being ported in; until
> then, functionality matches Core.

## Why a fork?

- Core's Songpal integration exposes a media player only; the device API
  exposes many more settings ("knobs") that are useful in automations.
- Since 1 December 2026, Core no longer accepts new integrations and
  existing ones evolve on Core's schedule; a Marketplace fork can ship
  fixes and features as soon as they are ready.
- A distinct domain (`songbuddy`) avoids colliding with the Core
  integration, so both can be installed side by side during migration.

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
- Volume control currently uses the first output terminal reported by
  the device/library.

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
