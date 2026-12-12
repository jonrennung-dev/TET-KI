"""Erzeugt tet_logo.ico aus dem PNG-Logo mit Pillow."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
PNG_PATH = ROOT / "assets" / "tet_logo.png"
ICO_PATH = ROOT / "assets" / "tet_logo.ico"


def main() -> None:
    img = Image.open(PNG_PATH).convert("RGBA")
    sizes = [16, 32, 48, 64, 128, 256]
    icon = img.resize((256, 256), Image.LANCZOS).convert("RGBA")
    icon.save(ICO_PATH, format="ICO")
    print(f"Logo-ICO geschrieben: {ICO_PATH} (Höchste Auflösung: 256x256, Größen: {sizes})")


if __name__ == "__main__":
    main()
