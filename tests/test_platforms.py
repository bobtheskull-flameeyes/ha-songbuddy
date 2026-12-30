"""Unit tests for Songbuddy, with HA and the library stubbed out.

These exercise entity and coordinator logic only; they do not talk to a
device or a real Home Assistant instance.
"""

import asyncio
import enum
import importlib.util
import json
import pathlib
import re
import sys
import types
from types import SimpleNamespace

import pytest


def _stub(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


class _Entity:
    pass


class _Generic:
    def __class_getitem__(cls, item):
        return cls


class _CoordinatorEntity(_Entity, _Generic):
    def __init__(self, coordinator):
        self.coordinator = coordinator

    @property
    def available(self):
        return True


class _HomeAssistantError(Exception):
    def __init__(
        self,
        *args,
        translation_domain=None,
        translation_key=None,
        translation_placeholders=None,
    ):
        super().__init__(*args)
        self.translation_domain = translation_domain
        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders


class _ServiceValidationError(_HomeAssistantError):
    pass


class _DeviceInfo:
    def __init__(self, **kwargs):
        self.connections = kwargs.get("connections", set())
        self.identifiers = kwargs.get("identifiers", set())
        self.manufacturer = kwargs.get("manufacturer")
        self.model = kwargs.get("model")
        self.name = kwargs.get("name")
        self.serial_number = kwargs.get("serial_number")
        self.sw_version = kwargs.get("sw_version")


class _Feature(enum.IntFlag):
    VOLUME_SET = enum.auto()
    VOLUME_STEP = enum.auto()
    VOLUME_MUTE = enum.auto()
    SELECT_SOURCE = enum.auto()
    SELECT_SOUND_MODE = enum.auto()
    TURN_ON = enum.auto()
    TURN_OFF = enum.auto()
    PAUSE = enum.auto()
    PLAY = enum.auto()
    STOP = enum.auto()
    NEXT_TRACK = enum.auto()
    PREVIOUS_TRACK = enum.auto()
    INSTALL = enum.auto()


class _State(enum.Enum):
    OFF = "off"
    IDLE = "idle"
    PLAYING = "playing"
    PAUSED = "paused"


class _NumberMode(enum.Enum):
    AUTO = "auto"
    BOX = "box"
    SLIDER = "slider"


def _redact(data, to_redact):
    if isinstance(data, dict):
        return {
            key: "**REDACTED**" if key in to_redact else _redact(value, to_redact)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [_redact(item, to_redact) for item in data]
    return data


# --- Stub homeassistant -------------------------------------------------
_stub("homeassistant")
_stub(
    "homeassistant.const",
    CONF_NAME="name",
    EntityCategory=SimpleNamespace(CONFIG="config", DIAGNOSTIC="diagnostic"),
    Platform=SimpleNamespace(
        MEDIA_PLAYER="media_player",
        NUMBER="number",
        SELECT="select",
        SWITCH="switch",
        UPDATE="update",
    ),
)
_stub("homeassistant.core", HomeAssistant=object)
_stub(
    "homeassistant.exceptions",
    HomeAssistantError=_HomeAssistantError,
    ServiceValidationError=_ServiceValidationError,
    ConfigEntryNotReady=Exception,
)
_stub("homeassistant.helpers")
_stub(
    "homeassistant.helpers.device_registry",
    DeviceInfo=_DeviceInfo,
    CONNECTION_NETWORK_MAC="mac",
    format_mac=lambda mac: mac.replace("-", ":").lower(),
)
_stub(
    "homeassistant.helpers.update_coordinator",
    CoordinatorEntity=_CoordinatorEntity,
    DataUpdateCoordinator=_Generic,
    UpdateFailed=Exception,
)
_stub("homeassistant.helpers.entity_platform", AddConfigEntryEntitiesCallback=object)
_stub("homeassistant.config_entries", ConfigEntry=_Generic)
_stub("homeassistant.components")
for platform, cls in [
    ("switch", "SwitchEntity"),
    ("select", "SelectEntity"),
]:
    _stub(f"homeassistant.components.{platform}", **{cls: _Entity})
_stub(
    "homeassistant.components.number",
    NumberEntity=_Entity,
    NumberMode=_NumberMode,
)
_stub(
    "homeassistant.components.update",
    UpdateDeviceClass=SimpleNamespace(FIRMWARE="firmware"),
    UpdateEntity=_Entity,
    UpdateEntityFeature=_Feature,
)
_stub(
    "homeassistant.components.media_player",
    MediaPlayerDeviceClass=SimpleNamespace(
        TV="tv", RECEIVER="receiver", SPEAKER="speaker"
    ),
    MediaPlayerEntity=_Entity,
    MediaPlayerEntityFeature=_Feature,
    MediaPlayerState=_State,
)
_stub("homeassistant.components.diagnostics", async_redact_data=_redact)


# --- Stub songpal library ----------------------------------------------
class _SongpalException(Exception):
    code = None


_stub("songpal", Device=object, SongpalException=_SongpalException)
_stub(
    "songpal.containers",
    SettingCandidate=object,
    SettingsEntry=object,
    Input=object,
    InterfaceInfo=object,
    PlayInfo=object,
    Power=object,
    Setting=object,
    SoftwareUpdateInfo=object,
    Sysinfo=object,
    Volume=object,
)


class _Change:
    pass


class _PowerChange(_Change):
    pass


class _SettingChange(_Change):
    pass


class _SoftwareUpdateChange(_Change):
    pass


class _VolumeChange(_Change):
    pass


class _ContentChange(_Change):
    pass


class _ConnectChange(_Change):
    pass


_stub(
    "songpal.notification",
    ChangeNotification=_Change,
    ConnectChange=_ConnectChange,
    ContentChange=_ContentChange,
    PowerChange=_PowerChange,
    SettingChange=_SettingChange,
    SoftwareUpdateChange=_SoftwareUpdateChange,
    VolumeChange=_VolumeChange,
)

BASE = pathlib.Path("custom_components/songbuddy")


def _load(name):
    spec = importlib.util.spec_from_file_location(
        f"songbuddy.{name}", BASE / f"{name}.py", submodule_search_locations=[]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"songbuddy.{name}"] = module
    spec.loader.exec_module(module)
    return module


_pkg = types.ModuleType("songbuddy")
_pkg.__path__ = [str(BASE)]
sys.modules["songbuddy"] = _pkg
const = _load("const")
coordinator_mod = _load("coordinator")
entity_mod = _load("entity")
switch_mod = _load("switch")
number_mod = _load("number")
select_mod = _load("select")
update_mod = _load("update")
media_mod = _load("media_player")
diagnostics_mod = _load("diagnostics")


# --- Helpers -------------------------------------------------------------
def _candidate(value, title=None, available=True, **kw):
    return SimpleNamespace(
        value=value,
        title=title or value,
        isAvailable=available,
        min=kw.get("min"),
        max=kw.get("max"),
        step=kw.get("step"),
    )


def _mapping(target, service="audio", set_api="setSoundSettings"):
    return SimpleNamespace(
        service=service,
        target=target,
        getApi={"name": "getSoundSettings"},
        setApi={"name": set_api} if set_api else {"name": ""},
        targetSuppl="",
    )


def _definition(title_id, type_, title, target=None, **kw):
    return SimpleNamespace(
        titleTextID=title_id,
        type=type_,
        title=title,
        is_directory=False,
        usage=kw.get("usage"),
        settings=None,
        deviceUIInfo=kw.get("deviceUIInfo", ""),
        apiMapping=kw.get("apiMapping", _mapping(target or title_id)),
    )


def _setting(title_id, type_, title, current, candidates, target=None):
    return SimpleNamespace(
        titleTextID=title_id,
        type=type_,
        title=title,
        target=target or title_id,
        currentValue=current,
        candidate=candidates,
        isAvailable=True,
    )


def _directory(title_id, children, usage=None):
    return SimpleNamespace(
        titleTextID=title_id,
        type="directory",
        title=None,
        is_directory=True,
        usage=usage,
        settings=children,
        deviceUIInfo=None,
        apiMapping=None,
    )


def _state(settings):
    return SimpleNamespace(
        unique_id="SERIAL1",
        settings={s.titleTextID: s for s in settings},
        device_info=_DeviceInfo(
            connections={("mac", "aa:bb:cc:dd:ee:ff")},
            identifiers={("songbuddy", "SERIAL1")},
            manufacturer="Sony Corporation",
            model="HT-A7000",
            name="HT-A7000",
            serial_number="SERIAL1",
            sw_version="1.0",
        ),
        system_information=SimpleNamespace(
            version="1.0",
            serialNumber="SERIAL1",
            macAddr="AA-BB-CC-DD-EE-FF",
            wirelessMacAddr=None,
        ),
        interface_info=SimpleNamespace(
            modelName="HT-A7000",
            productCategory="homeTheaterSystem",
            interfaceVersion="1.0",
        ),
        power=SimpleNamespace(status=True),
        volume=SimpleNamespace(
            volume=10,
            minVolume=0,
            maxVolume=50,
            step=1,
            mute="off",
            output="",
            is_muted=False,
        ),
        inputs=[],
        playing_content=None,
        sw_update_info=SimpleNamespace(
            isUpdatable=True,
            swInfo=SimpleNamespace(updatableVersion="1.1", swInfo="Bug fixes"),
        ),
    )


def _coordinator(settings, device=None):
    async def _refresh():
        return None

    return SimpleNamespace(
        data=_state(settings),
        name="HT-A7000",
        device=device,
        async_request_refresh=_refresh,
        settings_definitions=[],
        skipped_settings=[],
        last_update_success=True,
        listener_running=True,
    )


# --- Repository / manifest ----------------------------------------------
def test_domain_and_platforms():
    assert const.DOMAIN == "songbuddy"
    assert len(const.PLATFORMS) == 5
    for module in (switch_mod, number_mod, select_mod, update_mod, media_mod):
        assert module.PARALLEL_UPDATES == 1


def test_no_set_sound_setting_service():
    """The Core compatibility action was removed in 0.3.0."""
    assert not (BASE / "services.py").exists()
    assert not (BASE / "services.yaml").exists()
    assert not hasattr(media_mod.SongpalMediaPlayer, "async_set_sound_setting")
    icons = json.loads((BASE / "icons.json").read_text())
    assert "services" not in icons
    translations = (BASE / "translations/en.json").read_text()
    assert "set_sound_setting" not in translations


def test_manifest():
    manifest = json.loads((BASE / "manifest.json").read_text())
    assert list(manifest)[:2] == ["domain", "name"]
    assert manifest["version"] == "0.3.0"
    assert manifest["categories"] == ["media_entertainment.speakers_audio"]
    assert manifest["connectivity"] == ["network"]
    assert manifest["iot_class"] == "local_push"
    # Minimum version, not an exact pin: python-songpal is a Home
    # Assistant dependency (Core Songpal), and hassfest requires custom
    # integrations to follow along when Home Assistant updates it.
    assert manifest["requirements"] == ["python-songpal>=0.16.2"]
    assert "single_config_entry" not in manifest


def test_translations_are_resolved_and_complete():
    text = (BASE / "translations/en.json").read_text()
    # Custom integrations ship finished translations; [%key:...%] references
    # are only resolved when Core builds its translation files.
    assert "[%key:" not in text
    translations = json.loads(text)
    assert translations["config"]["step"]["reconfigure"]["title"]
    # Every exception translation key used in code exists in en.json.
    used = set()
    for path in BASE.glob("*.py"):
        used.update(re.findall(r'translation_key="([^"]+)"', path.read_text()))
    used.discard("firmware")  # entity translation, checked below
    used.discard("deprecated_yaml")  # repair issue, string lives in Core
    assert used <= set(translations["exceptions"])
    assert translations["entity"]["update"]["firmware"]["name"] == "Firmware"
    # strings.json is a Core-only file; custom integrations do not use it.
    assert not (BASE / "strings.json").exists()


# --- Settings tree flattening -------------------------------------------
def test_flatten_settings():
    night = _definition("sound-night", "booleanTarget", "Night", "nightMode")
    sound_field = _definition(
        "sound-equalizer-list", "enumTarget", "Preset EQ", "soundField"
    )
    device_name = _definition(
        "system-networkdevicename", "stringTarget", "Device Name", "deviceName"
    )
    version = _definition(
        "versioninfo-version", "stringTarget", "Version", "", set_api=None
    )
    version.apiMapping = _mapping("", service="system", set_api=None)
    sw_update = _definition("system-update", "booleanTarget", "Software Update", "")
    readonly = _definition("other-ssid", "stringTarget", "SSID", "")
    unmapped = _definition("sound-x", "booleanTarget", "X", "x", apiMapping=None)
    duplicate = _definition("sound-night", "booleanTarget", "Night", "nightMode")
    initial = _directory(
        None,
        [_definition("sound-night", "booleanTarget", "Night", "nightMode")],
        usage="initialSetting",
    )
    tree = [
        _directory(
            "sound",
            [night, sound_field, unmapped, duplicate],
        ),
        _directory("system", [device_name, version, sw_update, readonly]),
        initial,
    ]
    definitions, skipped = coordinator_mod.flatten_settings(tree)
    assert [d.titleTextID for d in definitions] == [
        "sound-night",
        "sound-equalizer-list",
    ]
    skipped_ids = {entry["titleTextID"] for entry in skipped}
    assert skipped_ids == {
        "system-networkdevicename",
        "versioninfo-version",
        "system-update",
        "other-ssid",
        "sound-x",
    }


def test_select_excludes_sound_field_by_target():
    sound_field = _definition(
        "sound-equalizer-list", "enumTarget", "Preset EQ", "soundField"
    )
    dual_mono = _definition("sound-dualmode", "enumTarget", "Dual Mono", "dualMono")
    assert select_mod.is_select_setting(sound_field) is False
    assert select_mod.is_select_setting(dual_mono) is True


# --- Entities -------------------------------------------------------------
def test_switch():
    definition = _definition("sound-night", "booleanTarget", "Night", "nightMode")
    setting = _setting(
        "sound-night",
        "booleanTarget",
        "Night",
        "on",
        [_candidate("on"), _candidate("off")],
        target="nightMode",
    )
    entity = switch_mod.SongpalSwitchEntity(_coordinator([setting]), definition)
    assert entity.is_on is True
    assert entity._attr_unique_id == "SERIAL1-sound-night"
    assert entity._attr_name == "Night"
    assert not hasattr(entity, "_attr_translation_key")


def test_switch_unknown_value():
    definition = _definition("sound-night", "booleanTarget", "Night", "nightMode")
    entity = switch_mod.SongpalSwitchEntity(_coordinator([]), definition)
    assert entity.is_on is None
    assert entity.available is False


def test_number():
    definition = _definition(
        "sound-subwoofer", "integerTarget", "Subwoofer Volume", "subwooferLevel"
    )
    cand = _candidate("5", min="-10", max="10", step="1")
    setting = _setting(
        "sound-subwoofer", "integerTarget", "Subwoofer Volume", "5", [cand]
    )
    entity = number_mod.SongpalNumberEntity(_coordinator([setting]), definition)
    assert entity.native_value == 5.0
    assert entity.native_min_value == -10.0
    assert entity.native_max_value == 10.0
    assert entity.native_step == 1.0


def test_number_missing_bounds():
    definition = _definition("sound-x", "integerTarget", "X", "x")
    setting = _setting(
        "sound-x", "integerTarget", "X", "not-a-number", [_candidate("1")]
    )
    entity = number_mod.SongpalNumberEntity(_coordinator([setting]), definition)
    assert entity.native_value is None
    assert entity.native_min_value == 0.0
    assert entity.native_max_value == 100.0
    assert entity.native_step == 1.0


def test_select():
    definition = _definition("sound-dualmode", "enumTarget", "Dual Mono", "dualMono")
    setting = _setting(
        "sound-dualmode",
        "enumTarget",
        "Dual Mono",
        "main",
        [_candidate("main", "Main"), _candidate("sub", "Sub")],
    )
    entity = select_mod.SongpalSelectEntity(_coordinator([setting]), definition)
    assert entity.options == ["Main", "Sub"]
    assert entity.current_option == "Main"
    with pytest.raises(_ServiceValidationError):
        asyncio.run(entity.async_select_option("Nope"))


def test_update():
    auto = _setting(
        "system-autoupdate",
        "booleanTarget",
        "Auto Update",
        "on",
        [_candidate("on"), _candidate("off")],
    )
    entity = update_mod.SongpalUpdateEntity(_coordinator([auto]))
    assert entity.installed_version == "1.0"
    assert entity.latest_version == "1.1"
    assert entity.auto_update is True
    assert entity.release_summary == "Bug fixes"
    assert entity._attr_unique_id == "SERIAL1-firmware"
    with pytest.raises(_ServiceValidationError):
        asyncio.run(entity.async_install("9.9", False))


def test_setting_update_error_is_translated():
    definition = _definition("sound-night", "booleanTarget", "Night", "nightMode")
    setting = _setting(
        "sound-night",
        "booleanTarget",
        "Night",
        "off",
        [_candidate("on"), _candidate("off")],
    )

    async def _fail(params):
        raise _SongpalException("boom")

    device = SimpleNamespace(services={"audio": {"setSoundSettings": _fail}})
    entity = switch_mod.SongpalSwitchEntity(
        _coordinator([setting], device=device), definition
    )
    with pytest.raises(_HomeAssistantError) as excinfo:
        asyncio.run(entity.async_turn_on())
    assert excinfo.value.translation_key == "communication_error"


# --- Coordinator notifications -------------------------------------------
def test_volume_notification_updates_state():
    """Regression: Volume.is_muted has no setter in python-songpal."""
    coordinator = object.__new__(coordinator_mod.SongpalCoordinator)
    coordinator.data = _state([])
    coordinator.name = "HT-A7000"
    coordinator.skipped_settings = []
    notified = []
    coordinator.async_set_updated_data = notified.append

    change = _VolumeChange()
    change.volume = 20
    change.output = ""
    change.mute = True
    asyncio.run(coordinator._handle_notification(change))

    assert coordinator.data.volume.volume == 20
    assert coordinator.data.volume.mute == "on"
    assert notified == [coordinator.data]


def test_unknown_setting_notification_rereads_tree():
    coordinator = object.__new__(coordinator_mod.SongpalCoordinator)
    coordinator.data = _state([])
    coordinator.name = "HT-A7000"
    coordinator.skipped_settings = [
        {"titleTextID": "system-networkdevicename", "type": "stringTarget"}
    ]
    coordinator._settings_tree_stale = False
    refreshed = []

    async def _refresh():
        refreshed.append(True)

    coordinator.async_request_refresh = _refresh

    skipped_change = _SettingChange()
    skipped_change.titleTextID = "system-networkdevicename"
    asyncio.run(coordinator._handle_notification(skipped_change))
    assert refreshed == []
    assert coordinator._settings_tree_stale is False

    unknown_change = _SettingChange()
    unknown_change.titleTextID = "sound-newthing"
    asyncio.run(coordinator._handle_notification(unknown_change))
    assert refreshed == [True]
    assert coordinator._settings_tree_stale is True


# --- Media player ----------------------------------------------------------
def _media_player(settings=None, device=None):
    coordinator = _coordinator(settings or [], device=device)
    return media_mod.SongpalMediaPlayer(coordinator), coordinator


def test_media_player_features_without_sound_modes():
    player, _ = _media_player()
    features = player.supported_features
    assert not features & _Feature.SELECT_SOUND_MODE
    assert not features & _Feature.SELECT_SOURCE
    assert features & _Feature.VOLUME_SET


def test_media_player_volume_clamped():
    player, coordinator = _media_player()
    calls = []

    async def _set_volume(value):
        calls.append(value)

    coordinator.data.volume.set_volume = _set_volume
    coordinator.data.volume.volume = 50
    asyncio.run(player.async_volume_up())
    asyncio.run(player.async_set_volume_level(1.5))
    coordinator.data.volume.volume = 0
    asyncio.run(player.async_volume_down())
    assert calls == [50, 50, 0]


def test_media_player_play_pause_guards():
    calls = []

    async def _pause(params):
        calls.append(params)

    device = SimpleNamespace(services={"avContent": {"pausePlayingContent": _pause}})
    player, coordinator = _media_player(device=device)
    coordinator.data.playing_content = SimpleNamespace(
        stateInfo=SimpleNamespace(state="PLAYING")
    )
    asyncio.run(player.async_media_play())
    assert calls == []
    asyncio.run(player.async_media_pause())
    assert calls == [{}]

    coordinator.data.playing_content.stateInfo.state = "PAUSED"
    asyncio.run(player.async_media_pause())
    assert calls == [{}]
    asyncio.run(player.async_media_play())
    assert calls == [{}, {}]


def test_media_player_invalid_source():
    player, _ = _media_player()
    with pytest.raises(_ServiceValidationError):
        asyncio.run(player.async_select_source("Nope"))


# --- Diagnostics -----------------------------------------------------------
def test_diagnostics_redacts_identifiers():
    coordinator = _coordinator([])
    entry = SimpleNamespace(
        data={
            "endpoint": "http://192.0.2.1:10000/sony",
            "name": "HT-A7000",
            "serial_number": "SERIAL1",
        },
        runtime_data=coordinator,
    )
    result = asyncio.run(
        diagnostics_mod.async_get_config_entry_diagnostics(None, entry)
    )
    assert result["entry_data"]["endpoint"] == "**REDACTED**"
    assert result["entry_data"]["serial_number"] == "**REDACTED**"
    assert result["device"]["serialNumber"] == "**REDACTED**"
    assert result["device"]["macAddr"] == "**REDACTED**"
    assert result["device"]["model"] == "HT-A7000"
    assert "192.0.2.1" not in json.dumps(result)
    assert "SERIAL1" not in json.dumps(result)
