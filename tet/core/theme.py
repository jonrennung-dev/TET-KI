"""TET Design-Tokens und Theme-Manager für PySide6 und Altsysteme."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from runtime_paths import user_data_path
from core.settings_service import APP_SETTINGS_FILE, read_settings

SETTINGS_FILE = APP_SETTINGS_FILE


def mix_hex_color(hex_color: str, factor: float) -> str:
    """Hellt eine Hex-Farbe auf (>1.0) oder dunkelt sie ab (<1.0)."""
    clean = hex_color.lstrip("#")
    if len(clean) != 6:
        return hex_color
    r = int(clean[0:2], 16)
    g = int(clean[2:4], 16)
    b = int(clean[4:6], 16)
    r = max(0, min(255, int(r * factor)))
    g = max(0, min(255, int(g * factor)))
    b = max(0, min(255, int(b * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


@dataclass
class ThemeTokens:
    bg_primary: str = "#0b1220"
    bg_surface: str = "#0f172a"
    bg_card: str = "#111c2f"
    bg_hover: str = "#172554"
    accent: str = "#2563eb"
    accent_hover: str = "#1d4ed8"
    accent_light: str = "#60a5fa"
    text_primary: str = "#f8fafc"
    text_secondary: str = "#94a3b8"
    text_muted: str = "#64748b"
    border: str = "#1e293b"
    border_accent: str = "#3b82f6"
    font_family: str = "Segoe UI"
    font_size: int = 10

    @classmethod
    def from_settings(cls, settings: dict | None = None) -> "ThemeTokens":
        """Erzeugt Tokens aus der zentralen Konfigurationsdatei oder übergebenem Dict."""
        if settings is None:
            settings = read_settings(APP_SETTINGS_FILE, user_data_path("einstellungen.json"))

        bg = settings.get("background_color", "#0b1220")
        accent = settings.get("accent_color", "#2563eb")
        font_size = settings.get("font_size", 10)

        return cls(
            bg_primary=bg,
            bg_surface=mix_hex_color(bg, 0.85),
            bg_card=mix_hex_color(bg, 1.25),
            bg_hover=mix_hex_color(accent, 0.4),
            accent=accent,
            accent_hover=mix_hex_color(accent, 0.82),
            accent_light=mix_hex_color(accent, 1.35),
            border=mix_hex_color(bg, 1.45),
            border_accent=accent,
            font_size=font_size,
        )

    def to_qss(self) -> str:
        """Gibt ein generisches QSS-Stylesheet mit den aktuellen Design-Tokens zurück."""
        return f"""
        QWidget {{
            background-color: {self.bg_primary};
            color: {self.text_primary};
            font-family: "{self.font_family}";
            font-size: {self.font_size}pt;
        }}
        QFrame.card {{
            background-color: {self.bg_card};
            border: 1px solid {self.border};
            border-radius: 8px;
        }}
        QPushButton {{
            background-color: {self.accent};
            color: #ffffff;
            border: none;
            border-radius: 6px;
            padding: 6px 14px;
            font-weight: bold;
        }}
        QPushButton:hover {{
            background-color: {self.accent_hover};
        }}
        QLineEdit, QTextEdit {{
            background-color: {self.bg_surface};
            color: {self.text_primary};
            border: 1px solid {self.border};
            border-radius: 6px;
            padding: 6px;
        }}
        QLineEdit:focus, QTextEdit:focus {{
            border: 1px solid {self.border_accent};
        }}
        QScrollBar:vertical {{
            background: {self.bg_surface};
            width: 10px;
            margin: 0px;
        }}
        QScrollBar::handle:vertical {{
            background: {self.accent};
            min-height: 20px;
            border-radius: 5px;
        }}
        """
