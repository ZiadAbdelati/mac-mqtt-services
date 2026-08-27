#!/usr/bin/env python3
"""MQTT/Home Assistant bridge for remote restart and shutdown of this Mac.

Publishes two Home Assistant MQTT button discovery payloads (Restart and
Shut Down) and, when the button is pressed in Home Assistant, executes the
matching command via sudo shutdown.  The sudoers entry
(/etc/sudoers.d/rofkek-mac-power) grants passwordless /sbin/shutdown only.
"""

from __future__ import annotations

import json
import logging
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Mapping

try:  # paho is an optional import for testability on development machines.
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover
    mqtt = None  # type: ignore[assignment]


LOGGER = logging.getLogger(__name__)

AVAILABILITY_TOPIC = "rack/mac/power/availability"
COMMAND_TOPICS = {
    "rack/mac/restart/set": ("restart", ("sudo", "/sbin/shutdown", "-r", "now")),
    "rack/mac/shutdown/set": ("shutdown", ("sudo", "/sbin/shutdown", "-h", "now")),
}
DISCOVERY_TOPIC = "homeassistant/button/{name}/config"


def discovery_payload(command_topic: str, name: str, unique_id: str,
                      icon: str) -> dict[str, Any]:
    """Return the Home Assistant MQTT button discovery payload for one button."""
    return {
        "name": name,
        "unique_id": unique_id,
        "command_topic": command_topic,
        "availability_topic": AVAILABILITY_TOPIC,
        "payload_available": "online",
        "payload_not_available": "offline",
        "payload_press": "PRESS",
        "icon": icon,
        "device": {
            "identifiers": ["rack_mac"],
            "manufacturer": "Rofkek",
            "model": "Rack Mac",
            "name": "Rack Mac",
        },
    }


class BridgeConfig:
    broker_host: str = "localhost"
    broker_port: int = 1883
    username: str | None = None
    password: str | None = None
    tls: bool = False
    ca_path: str | None = None
    client_id: str = "rack-mac-power-mqtt"

    @classmethod
    def from_json(cls, path: str | Path) -> "BridgeConfig":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        broker = data.get("broker") if isinstance(data.get("broker"), Mapping) else data
        cfg = cls()
        cfg.broker_host = str(broker.get("host", broker.get("hostname", cfg.broker_host)))
        cfg.broker_port = int(broker.get("port", cfg.broker_port))
        cfg.username = broker.get("username") or None
        cfg.password = broker.get("password") or None
        cfg.tls = bool(broker.get("tls", False))
        cfg.ca_path = broker.get("ca_path") or None
        cfg.client_id = str(broker.get("client_id", cfg.client_id))
        return cfg

    def validate(self) -> None:
        if not self.broker_host.strip():
            raise ValueError("MQTT broker host is required")
        if not 1 <= self.broker_port <= 65535:
            raise ValueError("MQTT broker port must be from 1 to 65535")


class MacPowerBridge:
    """MQTT lifecycle, retained HA discovery, and power command dispatch."""

    def __init__(self, config: BridgeConfig | None = None,
                 mqtt_module: Any = None) -> None:
        self.config = config or BridgeConfig()
        self.client = None
        self.mqtt_module = mqtt_module if mqtt_module is not None else mqtt

    def _publish(self, topic: str, payload: Mapping[str, Any] | str,
                 retain: bool = True) -> None:
        if self.client is None:
            return
        body = json.dumps(payload, separators=(",", ":")) if isinstance(payload, Mapping) else payload
        self.client.publish(topic, body, qos=1, retain=retain)

    def on_connect(self, client: Any, userdata: Any, flags: Any,
                   reason_code: Any, properties: Any = None) -> None:
        try:
            connected = int(reason_code) == 0
        except (TypeError, ValueError):
            connected = getattr(reason_code, "value", reason_code) == 0
        if not connected:
            return
        for command_topic in COMMAND_TOPICS:
            client.subscribe(command_topic, qos=1)
        self._publish(DISCOVERY_TOPIC.format(name="rack_mac_restart"),
                      discovery_payload("rack/mac/restart/set", "Restart",
                                        "rack_mac_restart_button", "mdi:restart"))
        self._publish(DISCOVERY_TOPIC.format(name="rack_mac_shutdown"),
                      discovery_payload("rack/mac/shutdown/set", "Shut Down",
                                        "rack_mac_shutdown_button", "mdi:power"))
        self._publish(AVAILABILITY_TOPIC, "online")

    def on_message(self, client: Any, userdata: Any, message: Any) -> None:
        entry = COMMAND_TOPICS.get(message.topic)
        if entry is None:
            return
        action, command = entry
        payload = message.payload
        if isinstance(payload, (bytes, bytearray)):
            payload = payload.decode("utf-8", errors="replace")
        if str(payload).strip() != "PRESS":
            LOGGER.warning("Ignoring unexpected payload %r for %s", payload, action)
            return
        LOGGER.info("Remote %s requested; executing %r", action, " ".join(command))
        try:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            LOGGER.error("Failed to launch %s command: %s", action, exc)

    def start(self) -> "MacPowerBridge":
        if self.mqtt_module is None:
            raise RuntimeError("paho-mqtt is required to start the bridge")
        callback_api = getattr(getattr(self.mqtt_module, "CallbackAPIVersion", None), "VERSION2", None)
        if callback_api is None:
            self.client = self.mqtt_module.Client(client_id=self.config.client_id)
        else:
            self.client = self.mqtt_module.Client(callback_api, client_id=self.config.client_id)
        if self.config.username is not None:
            self.client.username_pw_set(self.config.username, self.config.password)
        if self.config.tls:
            tls_kwargs = {"ca_certs": self.config.ca_path} if self.config.ca_path else {}
            self.client.tls_set(**tls_kwargs)
        self.client.will_set(AVAILABILITY_TOPIC, "offline", qos=1, retain=True)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.connect(self.config.broker_host, self.config.broker_port, keepalive=60)
        self.client.loop_start()
        return self


def main(config_path: str = "config.json") -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    config = BridgeConfig.from_json(config_path)
    config.validate()
    bridge = MacPowerBridge(config=config).start()
    stop_event = threading.Event()

    def request_stop(signum: int, frame: Any) -> None:
        del signum, frame
        stop_event.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        stop_event.wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":  # pragma: no cover
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.json", help="path to JSON configuration")
    args = parser.parse_args()
    main(args.config)