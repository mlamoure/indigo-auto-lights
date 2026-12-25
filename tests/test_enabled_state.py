"""On/off commands for the zone and global devices must survive outdated copies.

Indigo hands out device copies, so a status sync can hold (or be given) a copy
from before the user's command. See tests/copy_semantics.py.
"""

import json
import threading
import time

import pytest

from tests.copy_semantics import DEVICE_ACTIONS, PLUGIN_ID, CopySemanticsServer

LIGHT, PRESENCE, LUMINANCE = 101, 201, 301

CONFIG = {
    "plugin_config": {
        "default_lock_duration": 5,
        "default_lock_extension_duration": 2,
        "global_behavior_variables": [],
    },
    "lighting_periods": [
        {
            "id": 1,
            "name": "All Day",
            "mode": "On and Off",
            "from_time_hour": 0,
            "from_time_minute": 0,
            "to_time_hour": 23,
            "to_time_minute": 59,
        }
    ],
    "zones": [
        {
            "name": "Test Zone",
            "lighting_period_ids": [1],
            "device_settings": {
                "on_lights_dev_ids": [LIGHT],
                "off_lights_dev_ids": [],
                "luminance_dev_ids": [LUMINANCE],
                "presence_dev_ids": [PRESENCE],
            },
            "minimum_luminance_settings": {
                "minimum_luminance": 100,
                "adjust_brightness": False,
            },
        }
    ],
}


class Home:
    """A real Plugin with one zone, running against a CopySemanticsServer."""

    def __init__(self, server, tmp_path):
        from plugin import Plugin

        self.server = server
        conf = tmp_path / "auto_lights_conf.json"
        conf.write_text(json.dumps(CONFIG))
        self.plugin = Plugin(PLUGIN_ID, "Auto Lights", "test", {})
        self.plugin._config_file_str = str(conf)
        server.plugin = self.plugin
        self.reload()

    def reload(self):
        self.plugin._init_config_and_agent()
        self.settle()

    @property
    def config(self):
        return self.plugin._agent.config

    @property
    def zone(self):
        return self.config.zones[0]

    # The cached ids: `indigo_dev.id` would read the device and use up a copy
    # queued by next_read_is_outdated() before the plugin gets it.
    @property
    def zone_dev_id(self):
        return self.zone._indigo_dev_id

    @property
    def global_dev_id(self):
        return self.config._indigo_dev_id

    def turn_on(self, dev_id):
        self.server.control(dev_id, DEVICE_ACTIONS.TurnOn)

    def turn_off(self, dev_id):
        self.server.control(dev_id, DEVICE_ACTIONS.TurnOff)

    def next_read_is_outdated(self, dev_id):
        """The next read of the device returns it as it is now."""
        self.server.stale_reads[dev_id] = [self.server.snapshot(dev_id)]

    def presence_changes_to(self, on):
        before = self.server.snapshot(PRESENCE)
        self.server.write_state(PRESENCE, "onOffState", on)
        self.plugin.deviceUpdated(before, self.server.snapshot(PRESENCE))

    def settle(self, timeout=5):
        """Wait until no light writer thread is running."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.zone.checked_out:
                time.sleep(0.15)
                if not self.zone.checked_out:
                    return
            time.sleep(0.02)
        raise AssertionError("zone never checked in")

    def pause_sync_on_other_thread(self):
        """Start a zone sync on another thread and stop it after it has taken
        its device copy. Returns a function that lets it finish."""
        paused, resume = threading.Event(), threading.Event()

        def pause():
            if threading.current_thread() is thread:
                paused.set()
                resume.wait(5)

        thread = threading.Thread(target=self.zone.sync_indigo_device)
        self.server.before_states_write = pause
        thread.start()
        assert paused.wait(5)

        def finish():
            resume.set()
            thread.join(5)
            assert not thread.is_alive()

        return finish


@pytest.fixture
def new_home(monkeypatch, tmp_path):
    """First start: the zone and global devices were just created."""
    server = CopySemanticsServer()
    server.install(monkeypatch)
    server.add(LIGHT, "dimmer", "Light")
    server.add(PRESENCE, "sensor", "Presence", on=True)
    server.add(LUMINANCE, "sensor", "Luminance", sensor_value=0)
    home = Home(server, tmp_path)
    yield home
    home.settle()
    home.plugin.shutdown()


@pytest.fixture
def home(new_home):
    """Zone and plugin enabled, the light already on."""
    new_home.turn_on(new_home.zone_dev_id)
    new_home.turn_on(new_home.global_dev_id)
    new_home.settle()
    assert new_home.server.is_on(LIGHT)
    new_home.server.commands.clear()
    return new_home


def assert_zone_enabled(home, expected):
    assert home.server.is_on(home.zone_dev_id) is expected
    assert home.zone.enabled is expected


# ------------------------------------------------------------------ zone device
def test_zone_off_survives_sync_running_on_another_thread(home):
    finish_sync = home.pause_sync_on_other_thread()
    home.turn_off(home.zone_dev_id)
    assert home.server.is_on(home.zone_dev_id) is False
    finish_sync()
    assert_zone_enabled(home, False)
    assert home.server.ui_value(home.zone_dev_id) == "Disabled"


def test_zone_on_survives_sync_running_on_another_thread(home):
    home.turn_off(home.zone_dev_id)
    finish_sync = home.pause_sync_on_other_thread()
    home.turn_on(home.zone_dev_id)
    finish_sync()
    assert_zone_enabled(home, True)
    assert home.server.ui_value(home.zone_dev_id) == "Enabled - Presence Active"


def test_zone_off_survives_outdated_copy_in_its_own_sync(home):
    home.next_read_is_outdated(home.zone_dev_id)
    home.turn_off(home.zone_dev_id)
    assert_zone_enabled(home, False)


def test_zone_on_survives_outdated_copy_in_its_own_sync(home):
    home.turn_off(home.zone_dev_id)
    home.next_read_is_outdated(home.zone_dev_id)
    home.turn_on(home.zone_dev_id)
    assert_zone_enabled(home, True)


def test_zone_turned_off_with_outdated_copy_leaves_lights_alone(home):
    home.next_read_is_outdated(home.zone_dev_id)
    home.turn_off(home.zone_dev_id)
    home.presence_changes_to(False)
    home.settle()
    assert home.server.commands == []


def test_zone_toggle_ignores_outdated_copy(home):
    outdated = home.server.snapshot(home.zone_dev_id)
    home.turn_off(home.zone_dev_id)
    home.server.control(home.zone_dev_id, DEVICE_ACTIONS.Toggle, dev=outdated)
    assert_zone_enabled(home, True)


def test_newly_created_zone_is_enabled(new_home):
    assert_zone_enabled(new_home, True)


@pytest.mark.parametrize("enabled", [True, False])
def test_reload_takes_zone_enabled_state_from_its_device(home, enabled):
    if not enabled:
        home.turn_off(home.zone_dev_id)
    old_zone = home.zone
    home.reload()
    assert home.zone is not old_zone
    assert_zone_enabled(home, enabled)


# ---------------------------------------------------------------- global device
def test_global_off_with_outdated_copy_stops_every_zone(home):
    home.next_read_is_outdated(home.global_dev_id)
    home.turn_off(home.global_dev_id)
    # Without the fix, the zone runs its "plugin globally disabled" plan.
    home.settle()
    assert home.server.commands == []
    assert home.config.enabled is False


def test_global_on_with_outdated_copy_runs_zones(home):
    home.turn_off(home.global_dev_id)
    home.server.write_state(LIGHT, "onOffState", False)
    home.server.write_state(LIGHT, "brightness", 0)
    home.next_read_is_outdated(home.global_dev_id)
    home.turn_on(home.global_dev_id)
    home.settle()
    assert home.server.commands == [(LIGHT, 100)]


def test_global_toggle_ignores_outdated_copy(home):
    outdated = home.server.snapshot(home.global_dev_id)
    home.turn_off(home.global_dev_id)
    home.server.control(home.global_dev_id, DEVICE_ACTIONS.Toggle, dev=outdated)
    assert home.server.is_on(home.global_dev_id) is True
    assert home.config.enabled is True


def test_newly_created_global_device_is_enabled(new_home):
    assert new_home.server.is_on(new_home.global_dev_id) is True
    assert new_home.config.enabled is True


def test_reload_takes_global_enabled_state_from_its_device(home):
    home.turn_off(home.global_dev_id)
    home.reload()
    assert home.config.enabled is False
