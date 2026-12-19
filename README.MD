Auto Lights is a lighting automation plugin for the Indigo Home Automation system.

---

## Features at a Glance

Auto Lights is an **opinionated** lighting behavior template for your home. It enables you to set up Lighting Zones (
this is intentionally vague, you can define a Zone to be whatever you want), and configure behavior for each Zone that
standardizes the way Indigo controls lights in your home.

I originally built Auto Lights for my own use in a sensor-rich home, where nearly every room is managed by Auto Lights.
However, Auto Lights can be used in less complex homes as well. The idea is to save you from configuring many many
Indigo Triggers and Variables to achieve a sophisticated level of automatic light control functionality to do things
like:

- **Multi-Zone Management**: Create and manage multiple “Zones” in Indigo from a single interface.
- **Presence-Based Lighting**: Use one or more presence sensors or timers and only turn on lights when someone is
  around.
- **Luminance-Aware**: Luminance device(s) can be defined, with a minimum luminance setting. This enabled the plugin to
  determine if the room
  is dark, or not, thus making the logic: If Presence while Dark and Period is set to Auto Lights Control -> Turn on the
  lights.
- **Zone Locking Mechanism**: Temporarily lock a Zone whenever a user manually overrides the lights, so the plugin won’t
  revert your change until the lock expires or is reset.
- **Automatic Dimming**: Auto Lights can optionally set the brightness to a % based on the current luminance level of
  the
  room. For example: target brightness = [1 - (current luminance / minimum luminance)] x 100.
- **Global Enable/Disable**: A single variable can switch off the entire Auto Lights system. Helpful for scenarios like
  turning off lights when you go to bed, or are not at home.
- **Clear Explainability**: Auto Lights tries to be transparent in why changes are being made (or not made) so that you
  can focus on tweaking your configuration to your needs.

Example output:
![event_log.png](screenshots/event_log.png)

---

## Requirements

1. **Indigo Version**
   Auto Lights is tested with the latest Indigo. Older versions may or may not be fully compatible.

2. **Lights to Control & Presence Devices**
   Almost any Indigo-compatible lighting device, plus some way of reporting presence to determine if a zone is occupied,
   such as a motion sensor or virtual presence device. Luminance sensors are optional, and give you the brightness-based
   dimming logic.

---

## The Web Config Editor

Use the [web editor](#screenshots) to group lights and presence sensors into zones, then choose
the lighting periods that apply to each zone.

The web configuration interface is integrated with Indigo's built-in Web Server (IWS):

- **No separate web server configuration needed** - no need to configure bind IPs, ports, or API keys
- **Built-in help** - Indigo serves the documentation and [Marked](https://www.npmjs.com/package/marked/v/18.4.2) locally, so help works without internet access.
- **Integrated authentication** - uses the same Indigo credentials as your Indigo web interface
- **Simple access** - available through Indigo's standard web server on port 8176

### Accessing the Web Configuration

There are two ways to access the web configuration interface:

1. **Via Indigo Menu** (easiest):
   - Go to **Plugins > Auto Lights > Open Web Configuration**
   - This will open the web interface in your default browser

2. **Direct URL**:
   - On the Indigo server: `http://localhost:8176/message/com.vtmikel.autolights/web_ui/`
   - From another computer on your network: `http://<indigo-server-ip>:8176/message/com.vtmikel.autolights/web_ui/`
   - You'll be prompted for your Indigo username and password

## AI Configuration via MCP Tools

Auto Lights is an MCP tool provider for the
[MCP Advanced Tools](https://github.com/mlamoure/indigo-mcp-server) plugin (formerly MCP Server; v2026.8.1+). When
both plugins are installed, AI assistants connected to MCP Advanced Tools can read and edit the
Auto Lights configuration through validated, self-describing tools (`autolights_get_config`,
`autolights_update_zone`, `autolights_create_lighting_period`, …) instead of editing the JSON
config file by hand.

- The tool catalog is advertised in `Contents/Resources/mcp-manifest.json` and served by the
  hidden `mcp_tool_invoke` action.
- Every change is validated against the config schema before saving, auto-backed-up, and
  hot-reloaded into the automation engine (note: each save resets all zone locks).
- No extra configuration is needed — MCP Advanced Tools discovers the manifest automatically.

## Documentation

See documentation [here](Auto%20Lights.indigoPlugin/Contents/Resources/static/Documentation.MD)

---

## Plugin Configuration

Access these settings via **Plugins > Auto Lights > Configure…** in Indigo:

1. **Event Logging Level**
   - 5 (Extra Debugging Messages)
   - 10 (Debugging Messages)
   - 20 (Informational Messages) - Default
   - 30 (Warning Messages)
   - 40 (Error Messages)
   - 50 (Critical Errors Only)

   This level applies to both the Indigo Event Log and the plugin's own `plugin.log` file
   (under Indigo's `Logs/com.vtmikel.autolights/`). Leave it at Informational unless you are
   debugging: at Debugging, a busy install writes hundreds of megabytes of `plugin.log` per day.

2. **Log non-action-taken events to the Indigo Event Log**
   When enabled, the plugin will log extra information about why actions were not taken (e.g., "Zone locked", "Luminance too high").
   Not recommended unless you are debugging your configuration.

---

## Plugin Options / Menu Items / Actions

Auto Lights Actions:

1. **Reset All Zone Locks**
   Clears lock timers on all Zones, letting Auto Lights resume control immediately.

2. **Reset Specific Zone Lock**
   Enables you to unlock just one Zone if you had a manual override but now want automation to resume.

Additionally, available under **Plugins > Auto Lights**:

1. **Open Web Configuration**
   Opens the web interface for configuring zones in your default browser. See [The Web Config Editor](#the-web-config-editor) for more details.

2. **Print All Locked Zones**
   Logs each locked Zone, showing when the lock will expire.

## Screenshots

These examples follow the Kitchen zone in a sample home.

### Lighting Zones

Select a zone name to edit it. The Kitchen has three lights, two presence devices and three linked lighting periods.

![Lighting Zones showing device and period counts for five sample zones](screenshots/zones.png)

### Zone Editor

Use the arrows to move devices between **Available** and **Selected**. In this example, Auto Lights
can turn the island pendants and counter lights on and off. The table lamp is in **Off Lights**,
so you turn it on manually and Auto Lights can turn it off when the kitchen is empty.

![Kitchen zone with three linked periods, two on and off lights, and one off-only lamp](screenshots/zone_edit.png)

### Lighting Periods

Check **Linked Zones** before editing a shared period. Changing the Evening hours here affects all
five zones. Select a zone name to adjust just that zone’s assignments.

![Lighting Periods showing start and end times and the zones that use each period](screenshots/lighting_periods.png)
