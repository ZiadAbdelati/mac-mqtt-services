# rack-screen-mqtt

MQTT/Home Assistant bridge for the brightness of a DDC/CI rack display.

Reads the current brightness of a specific display (matched by EDID serial,
with an exact model-name fallback) using `ddcctl`, publishes it to Home
Assistant, and applies brightness commands from HA back to the display via
DDC/CI VCP.

## Home Assistant entity

On connect the service publishes MQTT discovery for a single **number**
entity:

- **Brightness** — a 0–100% slider (`number.rack_screen_brightness`),
  device `DeskPi 2U Rack Screen`.

Topics (all under `rack/deskpi_screen/`):

| Topic | Purpose |
|---|---|
| `homeassistant/number/rack_screen_brightness/config` | HA discovery payload |
| `brightness/set` | command topic HA publishes to when the slider moves |
| `brightness/state` | retained current brightness |
| `availability` | retained `online`/`offline` (LWT on disconnect) |

The service polls the display every `poll_seconds` (default 60) and
republishes the state. Slider changes are coalesced so rapid updates don't
flood the monitor's DDC MCU.

## Configuration

Copy `config.example.json` to `config.json` and fill in:

```jsonc
{
  "broker": {
    "host": "192.168.1.100",      // MQTT broker
    "port": 1883,
    "username": "...",
    "password": "...",
    "tls": false,
    "ca_path": ""
  },
  "ddc": {
    "path": "/usr/local/bin/ddcctl"   // absolute path to ddcctl
  },
  "poll_seconds": 60
}
```

If you change the target display, edit the module constants `TARGET_SERIAL`
and `FALLBACK_DISPLAY_NAME` at the top of `rack_screen_mqtt.py` to match your
monitor's EDID.

## Requirements

- [ddcctl](https://github.com/kfix/ddcctl) installed and able to control your
  display.
- `paho-mqtt >= 2.0, < 3.0` (`pip install -r requirements.txt`).

## Scripts

- `preflight.py` — verifies the DDC path before the LaunchAgent is enabled
  (`--exercise` also does a set-to-30%/80%/restore write test).
- `configure.sh` — interactively writes `config.json` (mode 600).
- `start.sh` — runs the preflight exercise, then (re)loads and kicks the
  LaunchAgent. Intended to be run after the DDC adapter is plugged in.

## Troubleshooting

- **Entity unavailable in HA** — check the retained `availability` topic says
  `online`, and that the process is running:
  ```sh
  launchctl list | grep rack-screen-mqtt
  tail -f ~/Library/Logs/com.rofkek.rack-screen-mqtt/com.rofkek.rack-screen-mqtt.err.log
  ```
- **"DDC preflight failed"** — macOS can't read VCP brightness for the display
  via the current adapter. Replug/reboot first; a direct or DDC-capable video
  adapter may be required.