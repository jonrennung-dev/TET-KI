"""Startet die TET Web-Version (Flask-Backend)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Projektverzeichnis als Arbeitsverzeichnis setzen
app_directory = Path(__file__).resolve().parent.parent
os.chdir(app_directory)
sys.path.insert(0, str(app_directory))

from web import app

if __name__ == "__main__":
    print("=" * 50)
    print("TET Web-Version gestartet")
    print("Öffne http://localhost:5000 in deinem Browser")
    print("=" * 50)
    app.run(host="127.0.0.1", port=5000, debug=True)
