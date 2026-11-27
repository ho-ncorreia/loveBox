#!/usr/bin/env python3
"""Outil CLI pour envoyer un message de test à la LoveBox.

Exemples :
    python send_message.py --config ..\\box\\config.json "Je pense à toi !"
    python send_message.py --config ..\\box\\config.json --image photo.jpg "Regarde !"

Écoute aussi le topic ack pour afficher la confirmation d'ouverture.
"""
import argparse
import base64
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt


def main():
    parser = argparse.ArgumentParser(description="Envoi d'un message LoveBox")
    parser.add_argument("text", nargs="?", default="")
    parser.add_argument("--config", required=True, help="config.json de la box")
    parser.add_argument("--image", help="fichier image à joindre")
    parser.add_argument("--sender", default="CLI")
    parser.add_argument("--wait-ack", type=float, default=0,
                        help="secondes d'attente de la confirmation (0 = pas d'attente)")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))["mqtt"]
    box = cfg["box_id"]

    msg = {
        "id": str(uuid.uuid4()),
        "type": "image" if args.image else "text",
        "text": args.text,
        "sender": args.sender,
        "sent_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if args.image:
        msg["image_b64"] = base64.b64encode(Path(args.image).read_bytes()).decode()

    got_ack = []

    def on_connect(client, userdata, flags, reason_code, properties):
        if args.wait_ack:
            client.subscribe(f"lovebox/{box}/ack", qos=1)
        client.publish(f"lovebox/{box}/inbox", json.dumps(msg, ensure_ascii=False),
                       qos=1)
        print(f"-> message {msg['id']} publié sur lovebox/{box}/inbox")

    def on_message(client, userdata, m):
        ack = json.loads(m.payload.decode())
        if ack.get("message_id") == msg["id"]:
            print(f"<- ACK : ouvert à {ack['opened_at']} "
                  f"après {ack['spin_seconds']} s de rotation")
            got_ack.append(True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"lovebox-cli-{uuid.uuid4().hex[:8]}")
    if cfg.get("username"):
        client.username_pw_set(cfg["username"], cfg.get("password", ""))
    if cfg.get("use_tls", True):
        client.tls_set()
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(cfg["host"],
                   int(cfg.get("port", 8883 if cfg.get("use_tls", True) else 1883)),
                   keepalive=30)

    client.loop_start()
    deadline = time.time() + max(args.wait_ack, 3)
    while time.time() < deadline and not got_ack:
        time.sleep(0.2)
    client.loop_stop()
    client.disconnect()

    if args.wait_ack and not got_ack:
        print("(pas de confirmation reçue dans le délai)")
        sys.exit(2)


if __name__ == "__main__":
    main()
