"""Dauerhafter Desktop-Adapter fuer die lokale TET-Synchronisierung."""

import json
import os
from pathlib import Path
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

MAX_OUTBOX_MESSAGES = 256
MAX_MESSAGE_BYTES = 700


class TETSyncClient:
    def __init__(self, base="http://127.0.0.1:8765", cursor_file=None, timeout=1.5):
        self.base = base.rstrip("/")
        self.timeout = timeout
        default_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "TET"
        self.cursor_file = (
            Path(cursor_file) if cursor_file else default_dir / "sync_cursor.json"
        )
        self._lock = threading.RLock()
        self.cursor, self.outbox = self._load_state()
        self.fetch_cursor = self.cursor

    def _load_state(self):
        try:
            data = json.loads(self.cursor_file.read_text(encoding="utf-8"))
            cursor = max(0, int(data.get("cursor", 0)))
            pending = data.get("outbox", [])
            if not isinstance(pending, list):
                pending = []
            cleaned = []
            seen = set()
            for item in pending[:MAX_OUTBOX_MESSAGES]:
                if not isinstance(item, dict):
                    continue
                mid = item.get("id")
                role = item.get("role")
                content = item.get("content")
                if (
                    isinstance(mid, str)
                    and 1 <= len(mid) <= 64
                    and mid not in seen
                    and role in ("user", "assistant", "system")
                    and isinstance(content, str)
                    and 0 < len(content.encode("utf-8")) <= MAX_MESSAGE_BYTES
                ):
                    cleaned.append({"id": mid, "role": role, "content": content})
                    seen.add(mid)
            return cursor, cleaned
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return 0, []

    def _save_state(self):
        payload = {"cursor": self.cursor, "outbox": self.outbox}
        tmp_name = None
        try:
            self.cursor_file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                newline="\n",
                dir=str(self.cursor_file.parent),
                prefix=self.cursor_file.name + ".",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_name = tmp.name
                json.dump(payload, tmp, ensure_ascii=False, separators=(",", ":"))
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_name, self.cursor_file)
            return True
        except OSError:
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            return False

    def _request(self, path, payload=None):
        data = (
            None
            if payload is None
            else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        )
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="GET" if data is None else "POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _flush_outbox(self, limit=2):
        sent = 0
        with self._lock:
            while self.outbox and sent < limit:
                item = dict(self.outbox[0])
                result = self._request("/messages", item)
                if not isinstance(result, dict) or not result.get("ok"):
                    raise RuntimeError("Bridge hat die Nachricht nicht bestaetigt")
                self.outbox.pop(0)
                if not self._save_state():
                    self.outbox.insert(0, item)
                    raise OSError("Outbox konnte nicht dauerhaft gespeichert werden")
                sent += 1
        return sent

    def send(self, text, role="user", message_id=None):
        if role not in ("user", "assistant", "system"):
            raise ValueError("ungueltige Nachrichtenrolle")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Nachricht darf nicht leer sein")
        try:
            encoded_length = len(text.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise ValueError("Nachricht enthaelt ungueltiges Unicode") from error
        if encoded_length > MAX_MESSAGE_BYTES:
            raise ValueError("Nachricht darf maximal 700 UTF-8-Bytes enthalten")
        mid = message_id or ("pc-" + uuid.uuid4().hex)
        if (
            not isinstance(mid, str)
            or not 1 <= len(mid) <= 64
            or not mid.isascii()
            or any(not (character.isalnum() or character in "-_.:")
                   for character in mid)
        ):
            raise ValueError("ungueltige Nachrichten-ID")
        item = {"id": mid, "role": role, "content": text}
        with self._lock:
            existing = next((entry for entry in self.outbox if entry["id"] == mid), None)
            if existing is not None:
                if existing != item:
                    raise ValueError(
                        "Nachrichten-ID bereits mit anderem Inhalt vorgemerkt"
                    )
            else:
                if len(self.outbox) >= MAX_OUTBOX_MESSAGES:
                    raise OverflowError("TET-Outbox ist voll")
                self.outbox.append(item)
                if not self._save_state():
                    self.outbox.pop()
                    raise OSError("Nachricht konnte nicht lokal gespeichert werden")
        try:
            self._flush_outbox(limit=1)
            return {"ok": True, "id": mid, "queued": False}
        except (
            OSError,
            urllib.error.URLError,
            TimeoutError,
            RuntimeError,
            ValueError,
        ):
            return {"ok": False, "id": mid, "queued": True}

    def receive(self):
        try:
            self._flush_outbox(limit=2)
        except (
            OSError,
            urllib.error.URLError,
            TimeoutError,
            RuntimeError,
            ValueError,
        ):
            pass
        url = "/messages?after=" + urllib.parse.quote(str(self.fetch_cursor))
        data = self._request(url)
        messages = data.get("messages", [])
        if messages:
            self.fetch_cursor = max(
                self.fetch_cursor,
                max(int(message.get("seq", 0)) for message in messages),
            )
        return messages

    def acknowledge(self, sequence):
        with self._lock:
            sequence = min(max(self.cursor, int(sequence)), self.fetch_cursor)
            if sequence > self.cursor:
                previous = self.cursor
                self.cursor = sequence
                if not self._save_state():
                    self.cursor = previous
            return self.cursor
