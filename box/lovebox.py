#!/usr/bin/env python3
"""LoveBox — application principale.

Cycle de vie :
 1. message reçu via MQTT  -> moteur ON (le cœur tourne), message stocké
 2. couvercle ouvert (reed) -> moteur OFF, affichage du message/image
 3. publication d'une confirmation (ack) avec la durée de rotation
 4. couvercle refermé       -> retour à l'écran d'accueil

Usage :
    python lovebox.py [--config config.json]

Mode simulation (sur PC, sans GPIO) : "simulation": true dans la config.
Touche 'o' = ouvrir/fermer le couvercle, Échap = quitter.
"""
import argparse
import json
import logging
import queue
import sys
import time
import locale
from datetime import datetime

from pathlib import Path

from display import Display
from hardware import LidSensor, Motor
from mqtt_link import MqttLink
from store import MessageStore
from weather import WeatherService

locale.setlocale(locale.LC_TIME, "fr_FR.utf8")
log = logging.getLogger("lovebox")

BASE_DIR = Path(__file__).resolve().parent


class LoveBox:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.sim = bool(cfg.get("simulation", False))
        data_dir = BASE_DIR / "data"
        data_dir.mkdir(exist_ok=True)

        self.store = MessageStore(data_dir)
        self.display = Display(cfg.get("display", {}), sim=self.sim, data_dir=data_dir)
        self.motor = Motor(cfg.get("motor", {}), sim=self.sim)
        self.lid = LidSensor(cfg.get("lid", {}), sim=self.sim, data_dir=data_dir)

        self.inbox_q = queue.Queue()
        self.link = MqttLink(cfg["mqtt"], on_inbox=self.inbox_q.put)
        self.weather = WeatherService(cfg.get("weather", {}))

        self.lid_was_open = self.lid.is_open()
        self.view = ("idle", None)
        self.dirty = True
        self._last_status = None

    # ------------------------------------------------------------------ main loop
    def run(self):
        self.link.start()
        log.info("LoveBox démarrée (sim=%s). Couvercle ouvert=%s, non-lus=%d",
                 self.sim, self.lid_was_open, self.store.unread_count())
        try:
            while True:
                for action in self.display.poll_events():
                    if action == "quit":
                        return
                    if action == "toggle_lid":
                        self.lid.sim_toggle()

                self._pump_inbox()
                self._poll_lid()
                self._update_motor()
                self._render()
                time.sleep(0.05)
        finally:
            self.motor.stop()
            self.weather.stop()
            self.link.stop()
            self.display.quit()

    # ------------------------------------------------------------------ steps
    def _pump_inbox(self):
        while True:
            try:
                payload = self.inbox_q.get_nowait()
            except queue.Empty:
                return
            msg = self.store.add_from_payload(payload)
            if msg is None:
                continue
            self.dirty = True
            if self.lid.is_open():
                # Boîte déjà ouverte : affichage immédiat, pas de rotation
                self._ack_and_show(msg)

    def _poll_lid(self):
        open_now = self.lid.is_open()
        if open_now == self.lid_was_open:
            return
        self.lid_was_open = open_now
        self.dirty = True
        if open_now:
            self._on_lid_open()
        else:
            self.view = ("idle", None)
            log.info("Couvercle fermé")

    def _on_lid_open(self):
        log.info("Couvercle OUVERT")
        self.motor.stop()
        unread = self.store.unread_messages()
        if unread:
            for msg in unread:
                self._ack_and_show(msg)
        else:
            latest = self.store.latest_message()
            self.view = ("message", latest) if latest else ("idle", None)

    def _ack_and_show(self, msg: dict):
        now = time.time()
        spin = max(0.0, now - msg["received_at_ts"])
        self.link.publish_ack({
            "type": "ack",
            "message_id": msg["id"],
            "box_id": self.cfg["mqtt"]["box_id"],
            "opened_at": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
            "spin_seconds": round(spin, 1),
        })
        self.store.mark_read(msg["id"], spin, now)
        self.view = ("message", msg)
        self.dirty = True

    def _update_motor(self):
        self.motor.set(self.store.has_unread() and not self.lid_was_open)

    def _render(self):
        status = {
            "online": self.link.connected,
            "unread": self.store.unread_count(),
            "spinning": self.motor.running,
            "dday": datetime.now().strftime("%A %d %b %y"), 
            "clock": datetime.now().strftime("%H:%M"),
            "weather": self.weather.summary(),
        }
        if not self.dirty and status == self._last_status:
            return
        self._last_status = status
        self.dirty = False
        kind, msg = self.view
        image_path = self.store.image_path(msg) if msg else None
        self.display.render(self.view, status, image_path)


def main():
    parser = argparse.ArgumentParser(description="LoveBox")
    parser.add_argument("--config", default=str(BASE_DIR / "config.json"))
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)-16s %(levelname)-7s %(message)s",
        stream=sys.stdout,
    )

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        log.error("Config introuvable : %s (copiez config.example.json)", cfg_path)
        sys.exit(1)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    LoveBox(cfg).run()


if __name__ == "__main__":
    main()
