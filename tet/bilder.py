import hashlib
import html
import os
import random
import re
from pathlib import Path
from runtime_paths import user_data_path

IMAGE_DIR = user_data_path("bilder")


def _safe_name(prompt):
    name = re.sub(r"[^a-zA-Z0-9äöüÄÖÜß]+", "_", prompt.lower()).strip("_")
    return (name[:40] or "bild") + ".svg"


def open_image(path):
    target = Path(path).resolve()
    if target.is_file():
        os.startfile(target)
        return True
    return False


def _detect_theme(lower_prompt):
    themes = {
        "nature": {"wald", "baum", "bäume", "baeume", "natur", "wiese", "berg", "berge", "landschaft", "garten", "pflanze"},
        "night": {"nacht", "mond", "sterne", "stern", "weltall", "weltraum", "galaxie", "dunkel", "kosmos", "astro"},
        "ocean": {"meer", "ozean", "wasser", "strand", "wellen", "welle", "schiff", "boot", "see", "fluss", "insel"},
        "sunset": {"sonnenuntergang", "abend", "morgen", "feuer", "rot", "sonne", "wüste", "wueste", "dämmerung", "daemmerung"},
        "tech": {"technik", "roboter", "cyber", "code", "programm", "stadt", "future", "digital", "matrix", "netzwerk", "computer"},
    }
    words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", lower_prompt))
    for theme, keywords in themes.items():
        if words & keywords:
            return theme
    return "abstract"


def _build_svg(prompt, theme, seed):
    randomizer = random.Random(seed)
    escaped = html.escape(prompt)

    if theme == "nature":
        grad_top, grad_bottom = "#1b4332", "#40916c"
        elements = []
        elements.append('<polygon points="0,420 180,260 380,450" fill="#2d6a4f" opacity="0.6"/>')
        elements.append('<polygon points="250,450 480,230 720,460" fill="#1b4332" opacity="0.75"/>')
        elements.append('<polygon points="520,460 670,290 800,430" fill="#2d6a4f" opacity="0.65"/>')
        elements.append('<circle cx="640" cy="140" r="50" fill="#fefae0" opacity="0.85"/>')
        for x in range(30, 780, 50):
            jitter_x = x + randomizer.randint(-12, 12)
            y = randomizer.randint(430, 480)
            h = randomizer.randint(45, 90)
            w = randomizer.randint(16, 28)
            elements.append(f'<polygon points="{jitter_x},{y-h} {jitter_x-w},{y} {jitter_x+w},{y}" fill="#081c15" opacity="0.9"/>')
        elements.append('<path d="M0 480 Q220 420 440 480 T800 460 V600 H0Z" fill="#081c15"/>')

    elif theme == "night":
        grad_top, grad_bottom = "#03071e", "#0f172a"
        elements = []
        for _ in range(45):
            sx = randomizer.randint(10, 790)
            sy = randomizer.randint(15, 420)
            sr = randomizer.uniform(1.2, 3.4)
            so = randomizer.uniform(0.4, 0.95)
            elements.append(f'<circle cx="{sx}" cy="{sy}" r="{sr:.1f}" fill="#ffffff" opacity="{so:.2f}"/>')
        elements.append('<circle cx="630" cy="130" r="55" fill="#fffbe0" opacity="0.95"/>')
        elements.append('<circle cx="610" cy="120" r="48" fill="#03071e" opacity="0.6"/>')
        for _ in range(3):
            nx = randomizer.randint(100, 700)
            ny = randomizer.randint(80, 300)
            elements.append(f'<circle cx="{nx}" cy="{ny}" r="110" fill="#3a0ca3" opacity="0.18" filter="url(#weich)"/>')
        elements.append('<path d="M0 470 Q240 410 500 470 T800 450 V600 H0Z" fill="#02040a"/>')

    elif theme == "ocean":
        grad_top, grad_bottom = "#0077b6", "#03045e"
        elements = []
        elements.append('<circle cx="400" cy="270" r="65" fill="#ffb703" opacity="0.9"/>')
        elements.append('<path d="M0 320 Q200 290 400 320 T800 310 V600 H0Z" fill="#0096c7" opacity="0.6"/>')
        elements.append('<path d="M0 380 Q220 340 440 380 T800 370 V600 H0Z" fill="#0077b6" opacity="0.75"/>')
        elements.append('<path d="M0 450 Q180 410 380 450 T800 440 V600 H0Z" fill="#023e8a" opacity="0.88"/>')
        elements.append('<path d="M0 520 Q250 480 500 520 T800 510 V600 H0Z" fill="#03045e"/>')

    elif theme == "sunset":
        grad_top, grad_bottom = "#3d0814", "#f77f00"
        elements = []
        elements.append('<circle cx="400" cy="380" r="95" fill="#fcbf49" opacity="0.95"/>')
        elements.append('<circle cx="400" cy="380" r="140" fill="#e76f51" opacity="0.25" filter="url(#weich)"/>')
        for i in range(4):
            cy = 150 + i * 50
            cw = randomizer.randint(220, 500)
            cx = randomizer.randint(50, 750)
            elements.append(f'<rect x="{cx-cw//2}" y="{cy}" width="{cw}" height="22" rx="11" fill="#d62828" opacity="0.4"/>')
        elements.append('<path d="M0 460 Q260 390 520 460 T800 440 V600 H0Z" fill="#1b0308"/>')

    elif theme == "tech":
        grad_top, grad_bottom = "#0b0c10", "#1f2833"
        elements = []
        for y in range(80, 520, 45):
            elements.append(f'<line x1="0" y1="{y}" x2="800" y2="{y}" stroke="#45a29e" stroke-width="1" opacity="0.2"/>')
        for x in range(40, 800, 60):
            elements.append(f'<line x1="{x}" y1="0" x2="{x}" y2="600" stroke="#45a29e" stroke-width="1" opacity="0.2"/>')
        for _ in range(16):
            cx = randomizer.randint(60, 740)
            cy = randomizer.randint(80, 480)
            elements.append(f'<circle cx="{cx}" cy="{cy}" r="4" fill="#66fcf1" opacity="0.8"/>')
        bx = 40
        while bx < 760:
            bw = randomizer.randint(40, 85)
            bh = randomizer.randint(100, 260)
            elements.append(f'<rect x="{bx}" y="{520-bh}" width="{bw}" height="{bh}" fill="#0b0c10" stroke="#66fcf1" stroke-width="1" opacity="0.85"/>')
            bx += bw + randomizer.randint(6, 18)
        elements.append('<rect x="0" y="520" width="800" height="80" fill="#050608"/>')

    else:
        colors = ["#176b87", "#f28f3b", "#d1495b", "#2a9d8f", "#264653", "#e9c46a", "#f4f1de"]
        grad_top = randomizer.choice(colors)
        grad_bottom = randomizer.choice([c for c in colors if c != grad_top])
        elements = []
        for _ in range(8):
            cx = randomizer.randint(40, 760)
            cy = randomizer.randint(60, 520)
            r = randomizer.randint(30, 120)
            col = randomizer.choice(colors)
            op = randomizer.uniform(0.35, 0.8)
            elements.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{col}" opacity="{op:.2f}"/>')
        for _ in range(5):
            rx = randomizer.randint(20, 680)
            ry = randomizer.randint(30, 480)
            rw = randomizer.randint(80, 240)
            rh = randomizer.randint(30, 120)
            col = randomizer.choice(colors)
            elements.append(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="16" fill="{col}" opacity="0.3" transform="rotate({randomizer.randint(-35, 35)} {rx} {ry})"/>')
        elements.append('<path d="M0 470 Q200 370 420 470 T800 450 V600 H0Z" fill="#102a43" opacity="0.75"/>')

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" role="img" aria-label="{escaped}">
  <defs>
    <linearGradient id="hintergrund" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{grad_top}"/>
      <stop offset="100%" stop-color="{grad_bottom}"/>
    </linearGradient>
    <filter id="weich"><feGaussianBlur stdDeviation="3"/></filter>
  </defs>
  <rect width="800" height="600" fill="url(#hintergrund)"/>
  {''.join(elements)}
  <rect x="0" y="500" width="800" height="100" fill="black" opacity="0.35"/>
  <text x="44" y="545" fill="white" font-family="Segoe UI, sans-serif" font-size="24" font-weight="600">{escaped}</text>
  <text x="44" y="575" fill="white" opacity="0.75" font-family="Segoe UI, sans-serif" font-size="14">Thema: {theme.capitalize()} | Rein lokal erstellt</text>
</svg>
'''
    return svg


def create_image(prompt):
    prompt = prompt.strip()
    if not prompt:
        return "Bitte beschreibe das Bild, das ich erstellen soll."
    seed = int(hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12], 16)
    theme = _detect_theme(prompt.lower())
    svg = _build_svg(prompt, theme, seed)

    IMAGE_DIR.mkdir(exist_ok=True)
    filename = _safe_name(prompt)
    path = IMAGE_DIR / filename
    path.write_text(svg, encoding="utf-8")
    return f"SVG-Grafik ({theme}) erstellt: {path}"
