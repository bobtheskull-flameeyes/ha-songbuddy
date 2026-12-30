# Songbuddy for Home Assistant

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=bobtheskull-flameeyes&repository=ha-songbuddy&category=integration)

Songbuddy — a pun on Songpal, your buddy for Sony Songpal devices —
is a fork of Home Assistant Core's Sony Songpal integration, published as a
Marketplace custom repository so it can be maintained and released
independently of Core. It controls Sony Songpal ("Audio Control API")
devices such as soundbars, AV receivers and wireless speakers — developed
and tested against a Sony HT-A7000 soundbar. Other Songpal devices should
work, but are untested; reports (with diagnostics, see below) are welcome.

> **Status: 0.3.0.** On top of the media player, Songbuddy exposes the
> device's settings as dedicated entities (see below), driven by a
> data-update coordinator with push notifications from the device.
> 0.3.0 removes the `songbuddy.set_sound_setting` action inherited from
> Core: the setting entities cover everything it could do. See
> "Migration" below if you used it.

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
- **Selects** for enum settings, e.g. Built-in Subwoofer Volume, Dual
  Mono, Repeat and Shuffle. (The sound-field setting stays on the media
  player as its sound mode and is not duplicated.)
- **Update** entity for firmware: installed/latest version, auto-update
  state, release summary when the device provides one, and install.

Setting entities are config-category entities; their names come from the
device, in the device's language. Boolean settings that some models
report as on/off enums are normalised to switches.

There is no `set_sound_setting` action. In Core that action existed
because there were no entities for the knobs; here every writable sound
setting is a switch, number, select or the media player's sound mode, so
the raw name/value escape hatch only bypassed validation. Settings the
entities do not cover — string settings such as the device name and time
zone, and the initial-setup subtree — were never reachable through that
action either (it only ever called the audio service's
`setSoundSettings`); they are listed in diagnostics as skipped settings.

Example automation fragment, using the entities instead of the old
action:

```yaml
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.ht_a7000_night
  - action: number.set_value
    target:
      entity_id: number.ht_a7000_subwoofer_volume
    data:
      value: 4
  - action: media_player.select_sound_mode
    target:
      entity_id: media_player.ht_a7000
    data:
      sound_mode: Movie
```

(Entity IDs depend on your device name and how Home Assistant named the
entities; check **Settings → Devices & services → Songbuddy**.)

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

If the device's address changes, use **Reconfigure** on the config entry
instead of removing it: entities, history and automations are kept.
Rediscovery over SSDP also updates the stored endpoint automatically for
entries that were set up through discovery.

## Removal

Remove the config entry under **Settings → Devices & services →
Songbuddy**, then uninstall the integration in **Settings →
Marketplace** and restart Home Assistant. Removing the entry deletes its
entities; automations referencing them need updating first if you are
moving back to Core Songpal.

## How data is updated

The device pushes state changes (power, volume, settings, playback,
firmware updates) over its notification websocket, and Songbuddy applies
them immediately. A poll every 45 seconds acts as a fallback and
re-syncs anything a missed notification left stale; if the notification
connection drops, the next poll reconnects it. Entities become
unavailable when the device cannot be reached.

## Migration from Core / a local custom component

- The domain differs (`songbuddy` vs `songpal`), so entities get new
  entity IDs and unique IDs. Automations, dashboards and helpers that
  reference the old entities need updating; there is no automatic
  migration of the existing config entry.
- `songpal.set_sound_setting` (and `songbuddy.set_sound_setting` in
  0.1.0–0.2.0) has no direct replacement action. Replace each call with
  the corresponding entity: `switch.turn_on`/`turn_off` for boolean
  settings such as `nightMode`, `number.set_value` for numeric settings
  such as `subwooferLevel`, `select.select_option` for enum settings,
  and `media_player.select_sound_mode` for `soundField`.
- Recommended path: install Songbuddy, add the device, update
  references, verify, then remove the old entry/custom component.

## Known limitations

- Enable the device's quick start-up / network standby mode if you want
  Home Assistant to turn it on.
- Volume control uses the device's (single) volume output; devices
  reporting multiple volume controls (multi-zone receivers) are not
  supported yet and fail setup with a clear error rather than silently
  controlling the wrong zone.
- String settings (device name, time zone, SSID, version) and the
  initial-setup settings subtree are not exposed as entities.
- The set of setting entities is fixed at setup. If a firmware update
  adds settings, reload the integration to create entities for them;
  Songbuddy logs when it notices new settings.
- Play/pause uses the device's toggle-only pause command, guarded by the
  current state. There is no seek or play-media support.
- Unique IDs are derived from the device serial/MAC plus the setting
  ID, so they differ from Core's even for the media player.
- The underlying `python-songpal` library is dormant upstream (last
  release 0.16.2); Songbuddy requires at least that version and follows Home
  Assistant when it updates the library.

## Troubleshooting

- **Device not discovered:** check it is on the same network and that
  SSDP/multicast reaches Home Assistant, or add it manually with its API
  endpoint. Bravia TVs are deliberately ignored; use the Bravia
  integration for those.
- **Cannot connect during setup:** the endpoint must be the API base,
  typically `http://<device-ip>:10000/sony`, and the device must be
  reachable (network standby for waking it).
- **Entities unavailable:** the device stopped answering; check power
  and network. The integration recovers on its own when it returns.
- **Reporting a problem:** download diagnostics from the config entry
  menu (**Settings → Devices & services → Songbuddy → ⋮ → Download
  diagnostics**) and attach them to the issue. The endpoint, serial
  number and MAC addresses are redacted.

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
