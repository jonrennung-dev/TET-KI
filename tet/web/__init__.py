"""TET Web-Interface: Flask-Backend für die webbasierte Oberfläche."""

from __future__ import annotations

import os
from flask import Flask, send_from_directory

from web.api import api_bp

def create_app() -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["JSON_AS_ASCII"] = False
    app.config["JSON_SORT_KEYS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.route("/")
    def index():
        """Liefert die Haupt-HTML-Seite der Web-Oberfläche."""
        return send_from_directory(app.static_folder, "index.html")

    @app.route("/<path:path>")
    def catch_all(path: str):
        """SPA-Fallback: leitet unbekannte Pfade auf index.html um."""
        if path.startswith("static/"):
            return send_from_directory(app.static_folder, path[len("static/"):])
        return send_from_directory(app.static_folder, "index.html")

    return app

app = create_app()
