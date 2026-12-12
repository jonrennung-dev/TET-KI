from __future__ import annotations

import argparse
from pathlib import Path

__version__ = "1.0.0"


def build_release_bundle(output_dir: str | Path = "dist/release", app_name: str = "TET", version: str = __version__) -> Path:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)

    svg_source = Path(__file__).resolve().parent / "assets" / "tet_icon.svg"
    svg_target = target / "tet_icon.svg"
    if svg_source.exists():
        svg_target.write_text(svg_source.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        svg_target.write_text(
            """<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 256 256\">\n  <defs>\n    <linearGradient id=\"g\" x1=\"0\" x2=\"1\" y1=\"0\" y2=\"1\">\n      <stop offset=\"0%\" stop-color=\"#60a5fa\"/>\n      <stop offset=\"100%\" stop-color=\"#2563eb\"/>\n    </linearGradient>\n  </defs>\n  <rect width=\"256\" height=\"256\" rx=\"44\" fill=\"#0f172a\"/>\n  <rect x=\"18\" y=\"18\" width=\"220\" height=\"220\" rx=\"32\" fill=\"url(#g)\" opacity=\"0.92\"/>\n  <path d=\"M62 174V82h26l30 52 30-52h26v92h-20V112l-36 62h-12l-36-62v62H62z\" fill=\"#f8fafc\"/>\n  <circle cx=\"177\" cy=\"90\" r=\"12\" fill=\"#f8fafc\"/>\n  <path d=\"M164 133h26v41h-26z\" fill=\"#f8fafc\"/>\n</svg>\n""",
            encoding="utf-8",
        )

    desktop_file = target / f"{app_name}.desktop"
    desktop_file.write_text(
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                f"Name={app_name}",
                "Comment=Lokaler Desktop-Assistent",
                "Exec=tet",
                f"Icon={svg_target.name}",
                "Terminal=false",
                "Categories=Utility;Office;Development;",
                "StartupNotify=true",
                "Version=1.0",
                "",
            ]
        ),
        encoding="utf-8",
    )

    launcher = target / "run_tet.sh"
    launcher.write_text(
        "#!/usr/bin/env bash\nset -e\npython -m start_tet \"$@\"\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)

    readme = target / "README.txt"
    readme.write_text(
        "\n".join(
            [
                f"{app_name} {version}",
                "",
                "Lokaler Desktop-Assistent mit lokalem Wissensmodell.",
                "",
                "Start: tet",
                "Offline-Modus: aktiviert",
                "Keine Cloud-APIs oder externen KI-Calls.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Erstellt ein Release-Produktpaket für TET.")
    parser.add_argument("--output", default="dist/release", help="Zielverzeichnis für das Release-Paket.")
    parser.add_argument("--name", default="TET", help="Produktname im Desktop-Launcher.")
    parser.add_argument("--version", default=__version__, help="Produktversion im Bundle.")
    args = parser.parse_args()

    bundle = build_release_bundle(args.output, args.name, args.version)
    print(f"Release bundle created at: {bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
