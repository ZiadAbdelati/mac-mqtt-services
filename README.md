# Mac MQTT Services

Two small Python services that bridge this Mac to Home Assistant over MQTT:

| Service | What it does |
|---|---|
| [`rack-screen-mqtt`](rack-screen-mqtt/) | Exposes the DDC/CI brightness of a rack display as an HA **number** entity (slider). |
| [`mac-power-mqtt`](mac-power-mqtt/) | Exposes **Restart** and **Shut Down** HA **button** entities to power-cycle this Mac remotely. |

Both publish [Home Assistant MQTT discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery)
messages, so the entities appear automatically once the MQTT integration in HA
points at the same broker. Each runs as a `launchd` LaunchAgent that keeps
itself alive and reconnects to the broker automatically.

## Requirements

- Python 3.11+ and `paho-mqtt >= 2.0` (only the rack-screen service strictly
  needs it; see its README).
- An MQTT broker reachable from this Mac (e.g. Mosquitto).
- Home Assistant with the MQTT integration configured.
- macOS (the power service relies on `sudo /sbin/shutdown`).

## Layout

```
rack-screen-mqtt/        brightness bridge
  rack_screen_mqtt.py    main service
  preflight.py           DDC self-test used by start.sh
  configure.sh           writes config.json interactively
  start.sh               starts the LaunchAgent after a DDC exercise
  requirements.txt       paho-mqtt>=2.0,<3.0
  config.example.json    template (copy to config.json and fill in)
  com.rofkek.rack-screen-mqtt.plist
mac-power-mqtt/          power-control bridge
  mac_power_mqtt.py      main service
  config.example.json    template (copy to config.json and fill in)
  sudoers.mac-power-mqtt passwordless /sbin/shutdown template
  com.rofkek.mac-power-mqtt.plist
```

The `config.json` files (containing broker credentials) are git-ignored; copy
the `config.example.json` files and fill in your broker details.

## Installing a service

1. Clone/copy the service's directory to
   `~/Library/Application Support/<label>/` (e.g.
   `com.rofkek.rack-screen-mqtt`).
2. Create a virtualenv in that directory and install requirements
   (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`).
3. Copy `config.example.json` to `config.json` and fill in broker settings.
4. Copy the `.plist` into `~/Library/LaunchAgents/`, editing the three paths
   to match your install location and username.
5. Load it:

   ```sh
   uid=$(id -u)
   launchctl bootout "gui/$uid/<label>" 2>/dev/null || true
   launchctl bootstrap "gui/$uid" ~/Library/LaunchAgents/<label>.plist
   launchctl enable "gui/$uid/<label>"
   launchctl kickstart -k "gui/$uid/<label>"
   ```

6. Check logs under `~/Library/Logs/<label>/` for errors.

## Home Assistant entities

Each service publishes a discovery topic on connect and a retained
availability topic. If an entity shows as *unavailable* in HA, check that the
service process is running and that the retained availability topic says
`online` (you can inspect it with `mosquitto_sub`).

## Security notes

- The power service requires a **passwordless `sudo`** rule for `/sbin/shutdown`
  only. Install the sudoers template carefully — see
  [`mac-power-mqtt/sudoers.mac-power-mqtt`](mac-power-mqtt/sudoers.mac-power-mqtt).
- Broker credentials live only in the (git-ignored) `config.json` files.