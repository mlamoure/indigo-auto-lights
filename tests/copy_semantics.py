"""An Indigo server stand-in that hands out device *copies*, as real Indigo does.

The default stub in conftest.py returns the live, shared device object, so it
cannot reproduce bugs caused by acting on an outdated copy. Here every
`indigo.devices[id]` is a snapshot, and state only changes through
`updateState(s)OnServer` or a device command.

Opt in per test with `CopySemanticsServer().install(monkeypatch)`. It patches
attributes of the shared `indigo` stub (plugin modules already hold a reference
to that object), and monkeypatch restores them afterwards.
"""

import copy
import datetime
import threading
import types

import indigo

PLUGIN_ID = "com.vtmikel.autolights"

DEVICE_ACTIONS = types.SimpleNamespace(
    TurnOn="TurnOn", TurnOff="TurnOff", Toggle="Toggle", RequestStatus="RequestStatus"
)


class _SnapshotMixin:
    """A detached copy of one server record; writes go back to the server."""

    def __init__(self, server, record):
        self._server = server
        self.id = record["id"]
        self.name = record["name"]
        self.states = copy.deepcopy(record["states"])
        self.onState = self.onOffState = self.states["onOffState"]
        self.brightness = self.states.get("brightness", 0)
        self.sensorValue = record["sensor_value"]
        self.pluginId = record["plugin_id"]
        self.deviceTypeId = record["type_id"]
        self.pluginProps = dict(record["props"])
        self.lastChanged = record["last_changed"]

    def updateStateOnServer(self, key, value, uiValue=None):
        self._server.write_state(self.id, key, value, uiValue)

    def updateStatesOnServer(self, state_list):
        if self._server.before_states_write:
            self._server.before_states_write()
        for item in state_list:
            self._server.write_state(self.id, item["key"], item["value"])

    def replaceOnServer(self):
        self._server.records[self.id]["name"] = self.name


class _DimmerSnapshot(_SnapshotMixin, indigo.DimmerDevice):
    pass


class _RelaySnapshot(_SnapshotMixin, indigo.RelayDevice):
    pass


class _SensorSnapshot(_SnapshotMixin, indigo.Device):
    pass


_SNAPSHOT_CLASSES = {
    "dimmer": _DimmerSnapshot,
    "relay": _RelaySnapshot,
    "sensor": _SensorSnapshot,
}


class _Devices:
    def __init__(self, server):
        self._server = server

    def __getitem__(self, dev_id):
        return self._server.read(dev_id)

    def __iter__(self):
        return iter([self._server.snapshot(i) for i in list(self._server.records)])


class CopySemanticsServer:
    def __init__(self):
        self.records = {}
        self.plugin = None  # receives on/off commands for the plugin's devices
        self.commands = []  # (dev_id, brightness) sent to non-plugin devices
        self.stale_reads = {}  # dev_id -> snapshots served before current ones
        self.before_states_write = None  # called as updateStatesOnServer starts
        self._lock = threading.RLock()

    def install(self, monkeypatch):
        for name, value in {
            "devices": _Devices(self),
            "kDeviceAction": DEVICE_ACTIONS,
            "device": types.SimpleNamespace(
                create=self._create,
                turnOn=lambda dev_id, **_: self._command(dev_id, 100),
                turnOff=lambda dev_id, **_: self._command(dev_id, 0),
            ),
            "dimmer": types.SimpleNamespace(
                setBrightness=lambda dev_id, value, **_: self._command(dev_id, value)
            ),
        }.items():
            monkeypatch.setattr(indigo, name, value, raising=False)

    def add(self, dev_id, kind, name, on=False, sensor_value=None, **plugin_fields):
        states = {"onOffState": on, **plugin_fields.get("states", {})}
        if kind == "dimmer":
            states["brightness"] = 100 if on else 0
        self.records[dev_id] = {
            "id": dev_id,
            "kind": kind,
            "name": name,
            "states": states,
            "ui": {},
            "sensor_value": sensor_value,
            "plugin_id": plugin_fields.get("plugin_id", ""),
            "type_id": plugin_fields.get("type_id", ""),
            "props": plugin_fields.get("props", {}),
            "last_changed": datetime.datetime.now(),
        }

    def snapshot(self, dev_id):
        with self._lock:
            record = self.records[dev_id]
            return _SNAPSHOT_CLASSES[record["kind"]](self, record)

    def read(self, dev_id):
        with self._lock:
            if self.stale_reads.get(dev_id):
                return self.stale_reads[dev_id].pop(0)
            return self.snapshot(dev_id)

    def write_state(self, dev_id, key, value, ui=None):
        with self._lock:
            record = self.records[dev_id]
            record["states"][key] = value
            if ui is not None:
                record["ui"][key] = ui
            record["last_changed"] = datetime.datetime.now()

    def is_on(self, dev_id):
        return self.records[dev_id]["states"]["onOffState"]

    def ui_value(self, dev_id):
        return self.records[dev_id]["ui"].get("onOffState")

    def control(self, dev_id, action, dev=None):
        """Deliver an on/off/toggle command for one of the plugin's devices."""
        self.plugin.actionControlDevice(
            types.SimpleNamespace(deviceAction=action), dev or self.snapshot(dev_id)
        )

    def _command(self, dev_id, brightness):
        record = self.records[dev_id]
        if record["plugin_id"] == PLUGIN_ID:
            actions = DEVICE_ACTIONS
            self.control(dev_id, actions.TurnOn if brightness else actions.TurnOff)
            return
        self.commands.append((dev_id, brightness))
        self.write_state(dev_id, "onOffState", brightness > 0)
        if record["kind"] == "dimmer":
            self.write_state(dev_id, "brightness", brightness)

    def _create(self, protocol, name, address, deviceTypeId, props):
        dev_id = max(self.records, default=0) + 1
        self.add(
            dev_id,
            "relay",
            name,
            plugin_id=PLUGIN_ID,
            type_id=deviceTypeId,
            props=props,
            states={"zone_locked": False},
        )
        return self.snapshot(dev_id)
