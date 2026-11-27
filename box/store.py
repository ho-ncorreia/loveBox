"""Persistance locale des messages de la LoveBox (JSON + images sur disque)."""
import base64
import json
import logging
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

log = logging.getLogger("lovebox.store")


class MessageStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.images_dir = self.data_dir / "images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.file = self.data_dir / "messages.json"
        self.messages = []
        self._load()

    # ------------------------------------------------------------------ load/save
    def _load(self):
        if self.file.exists():
            try:
                self.messages = json.loads(self.file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                log.exception("messages.json illisible, repart de zéro")
                self.messages = []

    def _save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.messages, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(self.file)

    # ------------------------------------------------------------------ queries
    def _ids(self):
        return {m["id"] for m in self.messages}

    def has_unread(self):
        return any(m["unread"] for m in self.messages)

    def unread_messages(self):
        return [m for m in self.messages if m["unread"]]

    def latest_message(self):
        return self.messages[-1] if self.messages else None

    def unread_count(self):
        return sum(1 for m in self.messages if m["unread"])

    # ------------------------------------------------------------------ mutations
    def add_from_payload(self, payload: dict):
        """Ajoute un message reçu via MQTT. Retourne le message, ou None si doublon."""
        msg_id = str(payload.get("id") or uuid.uuid4())
        if msg_id in self._ids():
            log.info("Message %s déjà connu, ignoré", msg_id)
            return None

        now = time.time()
        msg = {
            "id": msg_id,
            "type": payload.get("type", "text"),
            "text": payload.get("text", ""),
            "sender": payload.get("sender", ""),
            "sent_at": payload.get("sent_at", ""),
            "received_at_ts": now,
            "received_at": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
            "image_file": None,
            "unread": True,
            "opened_at": None,
            "spin_seconds": None,
        }

        if msg["type"] == "image":
            path = self._store_image(msg_id, payload)
            if path is None:
                log.warning("Image du message %s irrécupérable, bascule en texte", msg_id)
                msg["type"] = "text"
                msg["text"] = msg["text"] or "(image non reçue)"
            else:
                msg["image_file"] = path.name

        self.messages.append(msg)
        # Évite que l'historique grossisse indéfiniment
        self.messages = self.messages[-200:]
        self._save()
        log.info("Nouveau message %s de %s (%s)", msg_id, msg["sender"], msg["type"])
        return msg

    def _store_image(self, msg_id: str, payload: dict):
        path = self.images_dir / f"{msg_id}.jpg"
        b64 = payload.get("image_b64")
        url = payload.get("image_url")
        try:
            if b64:
                path.write_bytes(base64.b64decode(b64))
                return path
            if url:
                with urllib.request.urlopen(url, timeout=20) as resp:
                    path.write_bytes(resp.read())
                return path
        except Exception:
            log.exception("Échec de récupération de l'image %s", msg_id)
        return None

    def mark_read(self, msg_id: str, spin_seconds: float, opened_ts: float):
        for m in self.messages:
            if m["id"] == msg_id:
                m["unread"] = False
                m["spin_seconds"] = round(spin_seconds, 1)
                m["opened_at"] = datetime.fromtimestamp(opened_ts).isoformat(
                    timespec="seconds")
        self._save()

    def image_path(self, msg: dict):
        if msg and msg.get("image_file"):
            p = self.images_dir / msg["image_file"]
            if p.exists():
                return p
        return None
