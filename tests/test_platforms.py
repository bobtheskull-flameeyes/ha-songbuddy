"""Unit tests for Songbuddy setting entities, with HA/library stubbed out.

These exercise entity logic only; they do not talk to a device or a real
Home Assistant instance.
"""

import importlib.util
import pathlib
import sys
import types
from types import SimpleNamespace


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


# --- Stub homeassistant -------------------------------------------------
ha = _stub("homeassistant")
_stub(
    "homeassistant.const",
    EntityCategory=SimpleNamespace(CONFIG="config"),
    Platform=SimpleNamespace(
        MEDIA_PLAYER="media_player",
        NUMBER="number",
        SELECT="select",
        SWITCH="switch",
        UPDATE="update",
    ),
)
_stub("homeassistant.core", HomeAssistant=object)
_stub("homeassistant.helpers")
_stub(
    "homeassistant.helpers.device_registry",
    DeviceInfo=lambda **kw: kw,
    CONNECTION_NETWORK_MAC="mac",
)
_stub(
    "homeassistant.helpers.update_coordinator",
    CoordinatorEntity=_CoordinatorEntity,
    DataUpdateCoordinator=_Generic,
    UpdateFailed=Exception,
)
_stub("homeassistant.helpers.entity_platform", AddConfigEntryEntitiesCallback=object)
_stub("homeassistant.config_entries", ConfigEntry=_Generic)
_stub("homeassistant.exceptions", ConfigEntryNotReady=Exception)
for platform, cls in [
    ("switch", "SwitchEntity"),
    ("number", "NumberEntity"),
    ("select", "SelectEntity"),
]:
    _stub(f"homeassistant.components.{platform}", **{cls: _Entity})
_stub("homeassistant.components")
_stub(
    "homeassistant.components.update",
    UpdateDeviceClass=SimpleNamespace(FIRMWARE="firmware"),
    UpdateEntity=_Entity,
    UpdateEntityFeature=SimpleNamespace(INSTALL=1),
)

# --- Stub songpal library ----------------------------------------------
_stub("songpal", Device=object, SongpalException=Exception)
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
_stub(
    "songpal.notification",
    ChangeNotification=object,
    ConnectChange=object,
    ContentChange=object,
    PowerChange=object,
    SettingChange=object,
    SoftwareUpdateChange=object,
    VolumeChange=object,
)

# Import platform modules directly (package __init__ needs full HA).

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


def _candidate(value, title=None, available=True, **kw):
    return SimpleNamespace(
        value=value, title=title or value, isAvailable=available, **kw
    )


def _setting(title_id, type_, title, current, candidates):
    return SimpleNamespace(
        titleTextID=title_id,
        type=type_,
        title=title,
        currentValue=current,
        candidate=candidates,
        isAvailable=True,
    )


def _coordinator(settings):
    state = SimpleNamespace(
        unique_id="SERIAL1",
        settings={s.titleTextID: s for s in settings},
        device_info={
            "connections": set(),
            "identifiers": {("songbuddy", "SERIAL1")},
            "manufacturer": "Sony Corporation",
            "model": "HT-A7000",
            "sw_version": "1.0",
        },
        system_information=SimpleNamespace(version="1.0"),
        sw_update_info=SimpleNamespace(
            isUpdatable=True, swInfo=SimpleNamespace(updatableVersion="1.1")
        ),
    )
    return SimpleNamespace(data=state, name="HT-A7000", device=None)


def test_domain():
    assert const.DOMAIN == "songbuddy"
    assert len(const.PLATFORMS) == 5


def test_switch():
    setting = _setting(
        "sound-night",
        "booleanTarget",
        "Night",
        "on",
        [_candidate("on"), _candidate("off")],
    )
    entity = switch_mod.SongpalSwitchEntity(_coordinator([setting]), setting)
    assert entity.is_on is True
    assert entity.unique_id if hasattr(entity, "unique_id") else True
    assert entity._attr_unique_id == "SERIAL1-sound-night"
    assert entity._attr_name == "Night"


def test_number():
    cand = _candidate("5", min="-10", max="10", step="1")
    setting = _setting(
        "sound-subwoofer", "integerTarget", "Subwoofer Volume", "5", [cand]
    )
    entity = number_mod.SongpalNumberEntity(_coordinator([setting]), setting)
    assert entity.native_value == 5.0
    assert entity.native_min_value == -10.0
    assert entity.native_max_value == 10.0
    assert entity.native_step == 1.0


def test_select():
    setting = _setting(
        "sound-dualmode",
        "enumTarget",
        "Dual Mono",
        "main",
        [_candidate("main", "Main"), _candidate("sub", "Sub")],
    )
    entity = select_mod.SongpalSelectEntity(_coordinator([setting]), setting)
    assert entity.options == ["Main", "Sub"]
    assert entity.current_option == "Main"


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
    assert entity._attr_unique_id == "SERIAL1-firmware"
