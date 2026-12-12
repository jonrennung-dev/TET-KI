"""Erzeugt tet_icon.ico aus dem SVG-Design (assets/tet_icon.svg) mit Pillow."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SVG_PATH = ROOT / "assets" / "tet_icon.svg"
ICO_PATH = ROOT / "assets" / "tet_icon.ico"

DARK = (15, 23, 42)        # #0f172a
BLUE_START = (96, 165, 250)  # #60a5fa
BLUE_END = (37, 99, 235)     # #2563eb
WHITE = (248, 250, 252)      # #f8fafc


def gradient_rect(draw, box, color1, color2, radius, vertical=True):
    """Rundes Rechteck mit linearem Farbverlauf (einfache Ann\u00e4herung)."""
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = y1 - y0
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=(0, 0, 0, 0))
    # Farbverlauf zeilenweise
    steps = h if vertical else w
    for i in range(steps):
        t = i / max(steps - 1, 1)
        r = int(color1[0] + (color2[0] - color1[0]) * t)
        g = int(color1[1] + (color2[1] - color1[1]) * t)
        b = int(color1[2] + (color2[2] - color1[2]) * t)
        if vertical:
            d.line((0, i, w - 1, i), fill=(r, g, b, 255))
        else:
            d.line((i, 0, i, h - 1), fill=(r, g, b, 255))
    # Maske mit abgerundeten Ecken anwenden
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    img.putalpha(mask)
    return img


def draw_t_shape(draw, box, fill, scale=1.0):
    """Zeichnet ein stilisiertes 'T' (analog zum SVG-Pfad)."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    # vertikaler Balken
    vb_w = 22 * scale
    vb_h = 92 * scale
    draw.rounded_rectangle(
        (cx - vb_w / 2, y0 + 14 * scale, cx + vb_w / 2, y0 + 14 * scale + vb_h),
        radius=6 * scale,
        fill=fill,
    )
    # oberer waagerechter Balken (Kopf des T)
    hb_w = 104 * scale
    hb_h = 26 * scale
    draw.rounded_rectangle(
        (cx - hb_w / 2, y0 + 14 * scale, cx + hb_w / 2, y0 + 14 * scale + hb_h),
        radius=6 * scale,
        fill=fill,
    )
    # kleiner Kreis rechts oben
    draw.ellipse((cx + 70 * scale, y0 + 30 * scale, cx + 94 * scale, y0 + 54 * scale), fill=fill)
    # kleiner Rechteck rechts unten (Cursor)
    draw.rounded_rectangle(
        (cx + 56 * scale, y0 + 115 * scale, cx + 80 * scale, y0 + 142 * scale),
        radius=4 * scale,
        fill=fill,
    )


def build_image(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = size * 0.07
    inner_box = (pad, pad, size - pad, size - pad)

    # Hintergrund (dunkel)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=size * 0.172, fill=DARK + (255,))

    # Blaues Innenfeld mit Verlauf
    grad = gradient_rect(draw, (0, 0, size, size), BLUE_START, BLUE_END, radius=int(size * 0.125))
    grad = grad.resize((size, size), Image.LANCZOS)
    # Maske: nur Innenbereich (mit Padding) sichtbar
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle(inner_box, radius=int(size * 0.125), fill=255)
    img.paste(grad, (0, 0), mask)

    # Weiße T-Grafik
    scale = size / 256.0
    draw_t_shape(draw, inner_box, WHITE + (255,), scale=scale)

    return img


def main() -> None:
    sizes = [16, 32, 48, 64, 128, 256]
    img = build_image(256).convert("RGBA")
    # Die ICO-Datei sollte die Auflösung der PNG so gut wie möglich erhalten.
    img.save(ICO_PATH, format="ICO")
    print(f"Icon geschrieben: {ICO_PATH} (Höchste Auflösung: 256x256, Größen: {sizes})")


if __name__ == "__main__":
    main()
