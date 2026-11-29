"""The web editor must never write into the shared config schema.

The WebConfigEditor's cached ``config_schema`` serves both the IWS web editor
(form generation) and the MCP tools (validation). The form builder used to
replace each JSON-Schema ``required`` array with a per-field bool in place, so
after any zones, zone, lighting-period or plugin-config page rendered, every MCP
config write failed with ``TypeError: 'bool' object is not iterable`` until the
plugin restarted, and nested required fields (device_settings) never showed as
required in the forms.
"""

import copy
import json

import pytest
from wtforms.validators import DataRequired

from config_web_editor.config_editor import WebConfigEditor
from config_web_editor.iws_form_helpers import generate_form_class_from_schema
from config_web_editor.iws_web_handler import IWSWebHandler
from mcp_api.config_tools import ConfigToolService
from mcp_api.tool_dispatcher import ToolDispatcher
from mcp_api.validator import validate_config

from tests.test_mcp_tools import SCHEMA_FILE, SEED_CONFIG

DEVICES = [
    {"id": 101, "name": "Ceiling", "class": "indigo.DimmerDevice"},
    {"id": 102, "name": "Lamp", "class": "indigo.DimmerDevice"},
    {"id": 301, "name": "Motion", "class": "indigo.SensorDevice"},
]
VARIABLES = [{"id": 500, "name": "min_lux"}]


@pytest.fixture
def env(tmp_path):
    editor = WebConfigEditor(
        config_file=tmp_path / "auto_lights_conf.json",
        schema_file=SCHEMA_FILE,
        backup_dir=tmp_path / "backups",
        auto_backup_dir=tmp_path / "auto_backups",
    )
    editor.config_file.write_text(json.dumps(SEED_CONFIG))
    editor.reload_config_callback = lambda: None
    editor._indigo_devices_cache["data"] = list(DEVICES)
    editor._indigo_variables_cache["data"] = list(VARIABLES)
    handler = IWSWebHandler(editor, "com.vtmikel.autolights")

    def request(method, page, body=None):
        reply = handler.handle_request(method, {}, body or {}, {"page": page})
        assert reply["status"] == 200, (method, page, reply["status"])
        return reply["content"]

    dispatcher = ToolDispatcher(ConfigToolService(editor))
    return editor, request, dispatcher


def _render_every_form_page(request):
    for page in (
        "zones",
        "zone/new",
        "zone/0",
        "lighting_periods",
        "lighting_period/new",
        "lighting_period/1",
        "plugin_config",
    ):
        request("GET", page)
    # the save handlers build the same forms
    request(
        "POST",
        "zone/0",
        {
            "name": "Kitchen",
            "lighting_period_ids": "1",
            "device_settings-on_lights_dev_ids": "101",
            "device_settings-presence_dev_ids": "301",
        },
    )
    request(
        "POST",
        "lighting_period/1",
        {
            "name": "All Day",
            "mode": "On and Off",
            "from_time_hour": "0",
            "from_time_minute": "0",
            "to_time_hour": "23",
            "to_time_minute": "45",
        },
    )
    request("POST", "plugin_config", {"default_lock_duration": "5"})


def test_rendering_and_saving_web_pages_leaves_the_schema_unchanged(env):
    editor, request, _ = env
    pristine = copy.deepcopy(editor.config_schema)
    _render_every_form_page(request)
    _render_every_form_page(request)
    assert editor.config_schema == pristine


def test_mcp_writes_still_validate_after_the_web_editor_renders(env):
    editor, request, dispatcher = env
    _render_every_form_page(request)

    assert (
        validate_config(
            json.loads(editor.config_file.read_text()), editor.config_schema
        )
        == []
    )
    reply = json.loads(
        dispatcher.dispatch(
            "create_lighting_period",
            json.dumps(
                {
                    "period": {
                        "name": "Evening",
                        "mode": "Off Only",
                        "from_time_hour": 21,
                        "from_time_minute": 30,
                        "to_time_hour": 22,
                        "to_time_minute": 30,
                    }
                }
            ),
        )
    )
    assert reply["status"] == "ok", reply
    reply = json.loads(
        dispatcher.dispatch(
            "update_zone",
            json.dumps(
                {
                    "zone_index": 0,
                    "expected_name": "Kitchen",
                    "zone": {"device_settings": {"on_lights_dev_ids": [101, 102]}},
                }
            ),
        )
    )
    assert reply["status"] == "ok", reply


def _is_required(field):
    return any(isinstance(v, DataRequired) for v in field.kwargs.get("validators", []))


def test_nested_required_fields_are_required_in_the_zone_form(env):
    editor, _, _ = env
    zone_schema = editor.config_schema["properties"]["zones"]["items"]
    for _ in range(2):  # the second build must see the same schema
        form_class = generate_form_class_from_schema(zone_schema)
        assert _is_required(form_class.name)
        device_settings = form_class.device_settings.args[0]
        assert _is_required(device_settings.on_lights_dev_ids)
        assert _is_required(device_settings.presence_dev_ids)
        assert not _is_required(device_settings.off_lights_dev_ids)
        assert not _is_required(device_settings.luminance_dev_ids)
