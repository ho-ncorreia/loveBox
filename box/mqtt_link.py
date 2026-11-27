"""Liaison MQTT de la LoveBox.

La box ouvre une connexion SORTANTE vers le broker (TLS 8883) et la maintient :
aucun port entrant nécessaire. Session persistante (clean_session=False) pour
recevoir en QoS 1 les messages arrivés pendant qu'elle était éteinte.

Topics :
  lovebox/<box_id>/inbox   messages entrants (JSON)
  lovebox/<box_id>/ack     confirmations d'ouverture (JSON)
  lovebox/<box_id>/status  "online"/"offline" (retained, LWT)
"""
import json
import logging

import paho.mqtt.client as mqtt

log = logging.getLogger("lovebox.mqtt")


class MqttLink:
    def __init__(self, cfg: dict, on_inbox):
        self.cfg = cfg
        self.on_inbox = on_inbox
        self.connected = False

        box = cfg["box_id"]
        self.t_inbox = f"lovebox/{box}/inbox"
        self.t_ack = f"lovebox/{box}/ack"
        self.t_status = f"lovebox/{box}/status"

        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"lovebox-{box}",
            clean_session=False,
            protocol=mqtt.MQTTv311,
        )
        if cfg.get("username"):
            self.client.username_pw_set(cfg["username"], cfg.get("password", ""))
        if cfg.get("use_tls", True):
            self.client.tls_set()
        self.client.will_set(self.t_status, "offline", qos=1, retain=True)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        host = self.cfg["host"]
        port = int(self.cfg.get("port", 8883 if self.cfg.get("use_tls", True) else 1883))
        log.info("Connexion MQTT -> %s:%s (box_id=%s)", host, port, self.cfg["box_id"])
        self.client.connect_async(host, port, keepalive=30)
        self.client.loop_start()

    def stop(self):
        try:
            self.client.publish(self.t_status, "offline", qos=1, retain=True)
            self.client.disconnect()
        finally:
            self.client.loop_stop()

    # ------------------------------------------------------------------ callbacks
    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code != 0:
            log.error("Connexion refusée : %s", reason_code)
            return
        self.connected = True
        log.info("Connecté au broker [OK]")
        client.subscribe(self.t_inbox, qos=1)
        client.publish(self.t_status, "online", qos=1, retain=True)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        log.warning("Déconnecté du broker (%s), reconnexion auto...", reason_code)

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            log.warning("Payload non-JSON ignoré sur %s", msg.topic)
            return
        if not isinstance(payload, dict):
            return
        self.on_inbox(payload)

    # ------------------------------------------------------------------ publish
    def publish_ack(self, ack: dict):
        payload = json.dumps(ack, ensure_ascii=False)
        self.client.publish(self.t_ack, payload, qos=1)
        log.info("Ack publié : %s", payload)
