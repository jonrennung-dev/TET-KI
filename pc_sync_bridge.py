#!/usr/bin/env python3
"""Lokale Zweiwege-Brücke zwischen TET Desktop und einem TET-Gerät."""

import argparse
import json
import sqlite3
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class Bridge:
    def __init__(self, device, token, db):
        self.device = device.rstrip("/")
        self.token = token
        self.db = sqlite3.connect(db, check_same_thread=False)
        self.lock = threading.Lock()
        self.device_cursor = 0
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS messages "
            "(id TEXT PRIMARY KEY, seq INTEGER, origin TEXT, role TEXT, content TEXT, timestamp INTEGER)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS bridge_meta "
            "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        row = self.db.execute(
            "SELECT value FROM bridge_meta WHERE key='device_cursor'"
        ).fetchone()
        if row:
            self.device_cursor = int(row[0])
        self.db.commit()

    def request(self, path, method="GET", payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            self.device + path,
            data=data,
            method=method,
            headers={"X-TET-Token": self.token, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=4) as response:
            return json.loads(response.read().decode())

    def send_pc(self, role, content, mid=None):
        if role not in ("user", "assistant", "system"):
            raise ValueError("Ungueltige Rolle")
        if not isinstance(content, str) or not content.strip() or len(content) > 700:
            raise ValueError("Nachricht ungueltig")
        mid = mid or ("pc-" + str(time.time_ns()))
        return self.request(
            "/api/v1/messages",
            "POST",
            {
                "id": mid,
                "origin": "pc",
                "role": role,
                "content": content,
                "timestamp": int(time.time()),
            },
        )

    def poll(self):
        result = self.request("/api/v1/messages?after=" + str(self.device_cursor))
        rows = result.get("messages", [])
        with self.lock:
            for message in rows:
                self.db.execute(
                    "INSERT OR IGNORE INTO messages"
                    "(id,seq,origin,role,content,timestamp) VALUES(?,?,?,?,?,?)",
                    (
                        message["id"],
                        message["seq"],
                        message["origin"],
                        message["role"],
                        message["content"],
                        message.get("timestamp", 0),
                    ),
                )
                self.device_cursor = max(
                    self.device_cursor, int(message["seq"])
                )
            self.db.execute(
                "INSERT OR REPLACE INTO bridge_meta(key,value) VALUES('device_cursor',?)",
                (str(self.device_cursor),),
            )
            self.db.commit()

    def get_local(self, after, limit=50):
        limit = max(1, min(int(limit), 100))
        with self.lock:
            rows = self.db.execute(
                "SELECT seq,id,origin,role,content,timestamp "
                "FROM messages WHERE seq>? ORDER BY seq LIMIT ?",
                (int(after), limit),
            ).fetchall()
        return [
            dict(seq=row[0], id=row[1], origin=row[2], role=row[3],
                 content=row[4], timestamp=row[5])
            for row in rows
        ]


class Handler(BaseHTTPRequestHandler):
    bridge = None

    def reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            self.reply(
                200,
                {"ok": True, "device": self.bridge.device, "cursor": self.bridge.device_cursor},
            )
            return
        if url.path == "/messages":
            try:
                self.bridge.poll()
                after = int(parse_qs(url.query).get("after", ["0"])[0])
                self.reply(200, {"messages": self.bridge.get_local(after)})
            except Exception as error:
                self.reply(503, {"error": str(error)})
            return
        self.reply(404, {"error": "not_found"})

    def do_POST(self):
        if urlparse(self.path).path != "/messages":
            self.reply(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 8192:
                raise ValueError("Ungueltige Nachrichtengroesse")
            data = json.loads(self.rfile.read(length))
            result = self.bridge.send_pc(
                data.get("role", "user"), data.get("content", ""), data.get("id")
            )
            self.reply(201, result)
        except Exception as error:
            self.reply(400, {"error": str(error)})

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--db", default="tet_sync.sqlite3")
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    bridge = Bridge(args.device, args.token, args.db)
    Handler.bridge = bridge
    try:
        bridge.poll()
        print("ESP32 erreichbar; Nachrichten werden synchronisiert.")
    except Exception as error:
        print("Noch keine ESP32-Verbindung:", error)
    print(
        "Desktop-TET Bridge: "
        f"http://{args.listen}:{args.port} (nur lokal erreichbar)"
    )
    ThreadingHTTPServer((args.listen, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
