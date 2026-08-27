# mac-power-mqtt

MQTT/Home Assistant bridge that lets you remotely **restart** or **shut down**
this Mac from Home Assistant.

## Home Assistant entities

On connect the service publishes MQTT discovery for two **button** entities on
a shared `Rack Mac` device:

- **Restart** (`button.rack_mac_restart`) — icon `mdi:restart`
- **Shut Down** (`button.rack_mac_shutdown`) — icon `mdi:power`

Topics:

| Topic | Purpose |
|---|---|
| `homeassistant/button/rack_mac_restart/config` | HA discovery payload |
| `homeassistant/button/rack_mac_shutdown/config` | HA discovery payload |
| `rack/mac/restart/set` | publish `PRESS` to restart the Mac |
| `rack/mac/shutdown/set` | publish `PRESS` to shut down the Mac |
| `rack/mac/power/availability` | retained `online`/`offline` (LWT on disconnect) |

Pressing a button in HA publishes `PRESS` to the matching command topic; the
service then runs `sudo /sbin/shutdown -r now` (restart) or
`sudo /sbin/shutdown -h now` (shut down).

## Prerequisite: passwordless sudo for /sbin/shutdown

The service runs as an unprivileged user (a `launchd` LaunchAgent), so it
needs a narrowly-scoped `sudo` rule to issue the shutdown command without a
password prompt. Install the template:

```sh
sudo cp sudoers.mac-power-mqtt /etc/sudoers.d/mac-power-mqtt
sudo chown root:wheel /etc/sudoers.d/mac-power-mqtt
sudo chmod 440 /etc/sudoers.d/mac-power-mqtt
```

Edit `/etc/sudoers.d/mac-power-mqtt` first to replace `USERNAME` with your
macOS username. Verify it works:

```sh
sudo -n /sbin/shutdown -k now   # safe: kicks users, does NOT power off
```

## Configuration

Copy `config.example.json` to `config.json` and fill in your broker details:

```jsonc
{
  "broker": {
    "host": "192.168.1.100",
    "port": 1883,
    "username": "...",
    "password": "...",
    "tls": false,
    "ca_path": ""
  }
}
```

## Requirements

- `paho-mqtt >= 2.0` (the service can share a venv with `rack-screen-mqtt`).
- The sudoers rule above.

## Safety

- Commands are fired via fixed argument lists (`subprocess.Popen`) — no shell,
  no injection.
- The retained availability topic lets HA gray out the buttons when this Mac
  is unreachable.
- Only `/sbin/shutdown` is granted passwordless, so a compromised MQTT topic
  cannot run arbitrary commands as root.