"""Trainings-Skript für den TET PyTorch Transformer.

Nutzung:
  python train_torch.py                      # Trainiert 'small' auf wissen.txt
  python train_torch.py --size medium        # Größeres Modell
  python train_torch.py --size nano --epochs 5 --quick-test
  python train_torch.py --data code_daten   # Auf Code-Daten trainieren
  python train_torch.py --resume             # Bestehendes Modell fortsetzen

Das Skript liest automatisch:
  - wissen.txt       (Basis-Wissen)
  - gelernt.txt      (durch Chat gelerntes Wissen)
  - code_daten/      (Code-Beispiele, wenn --data code_daten)
  - gespraeche.txt   (Dialoge, wenn --mit-dialogen)
"""

import argparse
import sys
import time
from pathlib import Path
from runtime_paths import user_data_path


# ---------------------------------------------------------------------------
# Datenladen
# ---------------------------------------------------------------------------

CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".java", ".c", ".h", ".cpp", ".cs",
    ".go", ".rs", ".md", ".txt", ".json", ".html", ".css",
}


def _candidate_checkpoint_path(source_path: Path) -> Path:
    source_path = Path(source_path)
    candidate_dir = source_path.parent / "candidates"
    timestamp = time.time_ns()
    candidate_path = candidate_dir / f"{source_path.stem}_{timestamp}{source_path.suffix}"
    while candidate_path.exists():
        timestamp += 1
        candidate_path = candidate_dir / f"{source_path.stem}_{timestamp}{source_path.suffix}"
    return candidate_path


def resolve_training_paths(
    size: str,
    output: str | Path | None = None,
    resume: bool = False,
    resume_from: str | Path | None = None,
    model_dir: Path = user_data_path("engine_modelle"),
) -> tuple[Path | None, Path]:
    default_checkpoint = Path(model_dir) / f"tet_{size}.pt"
    source_path = Path(resume_from) if resume_from is not None else default_checkpoint
    if resume and not source_path.is_file():
        raise FileNotFoundError(f"Resume-Checkpoint nicht gefunden: {source_path}")
    if not resume:
        source_path = None

    output_base = source_path or default_checkpoint
    output_path = Path(output) if output is not None else (
        _candidate_checkpoint_path(output_base) if output_base.exists() else output_base
    )
    if output_path.exists():
        raise FileExistsError(f"Ausgabepfad existiert bereits und wird nicht überschrieben: {output_path}")
    if source_path is not None and output_path.resolve() == source_path.resolve():
        raise ValueError("Resume-Quelle und Kandidaten-Ausgabe müssen verschiedene Dateien sein.")
    return source_path, output_path


def load_text_corpus(
    data_dir: str | None = None,
    include_dialogs: bool = False,
    include_learned: bool = True,
) -> str:
    """Lädt und kombiniert alle verfügbaren Textquellen."""
    parts = []
    total_chars = 0

    def add(label: str, text: str):
        nonlocal total_chars
        if text.strip():
            parts.append(text)
            total_chars += len(text)
            print(f"  OK {label}: {len(text):,} Zeichen")

    # wissen.txt (Haupt-Wissensbasis)
    wissen = user_data_path("wissen.txt")
    if wissen.is_file():
        add("wissen.txt", wissen.read_text(encoding="utf-8", errors="replace"))

    # gelernt.txt (durch Websuchen ergänztes Wissen)
    if include_learned:
        gelernt = user_data_path("gelernt.txt")
        if gelernt.is_file():
            add("gelernt.txt", gelernt.read_text(encoding="utf-8", errors="replace"))

    # gespraeche.txt (Dialogtraining)
    if include_dialogs:
        gespraeche = user_data_path("gespraeche.txt")
        if gespraeche.is_file():
            add("gespraeche.txt (Dialoge)", gespraeche.read_text(encoding="utf-8", errors="replace"))

    # Code-Daten-Ordner
    if data_dir:
        code_path = Path(data_dir)
        if code_path.is_dir():
            code_texts = []
            for ext in CODE_EXTENSIONS:
                for file in code_path.rglob(f"*{ext}"):
                    try:
                        content = file.read_text(encoding="utf-8", errors="replace")
                        if content.strip():
                            code_texts.append(content)
                    except Exception:
                        pass
            if code_texts:
                combined_code = "\n\n".join(code_texts)
                add(f"{data_dir}/ ({len(code_texts)} Dateien)", combined_code)

    if not parts:
        print("  ⚠ Keine Trainingsdaten gefunden! Erstelle wissen.txt mit eigenem Inhalt.")
        fallback = (
            "TET ist eine lokale KI. Sie lernt aus eigenen Texten. "
            "Neuronale Netze sind mathematische Modelle. "
            "Der Transformer ist eine moderne Architektur für Sprachmodelle. "
        ) * 100
        parts.append(fallback)
        total_chars = len(fallback)

    print(f"\n  Gesamt: {total_chars:,} Zeichen aus {len(parts)} Quellen")
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Trainings-Dashboard
# ---------------------------------------------------------------------------

class TrainingDashboard:
    """Einfaches ASCII-Dashboard für den Trainingsfortschritt."""

    def __init__(self, total_epochs: int, model_name: str, n_params: str):
        self.total_epochs = total_epochs
        self.losses = []
        self.ppls = []
        self.start_time = time.time()
        print(f"\n{'='*60}")
        print(f"  TET Transformer Training")
        print(f"  Modell: {model_name} ({n_params} Parameter)")
        print(f"  Epochen: {total_epochs}")
        print(f"{'='*60}\n")

    def update(self, epoch: int, epochs: int, loss: float, ppl: float):
        self.losses.append(loss)
        self.ppls.append(ppl)
        elapsed = time.time() - self.start_time
        eta = (elapsed / epoch) * (epochs - epoch) if epoch > 0 else 0

        # Fortschrittsbalken
        bar_len = 30
        filled = int(bar_len * epoch / epochs)
        bar = "█" * filled + "░" * (bar_len - filled)

        # Trend-Pfeil
        if len(self.losses) >= 2:
            trend = "↓" if self.losses[-1] < self.losses[-2] else "↑" if self.losses[-1] > self.losses[-2] else "→"
        else:
            trend = "·"

        print(
            f"  [{bar}] {epoch}/{epochs} | "
            f"Loss: {loss:.4f} {trend} | "
            f"PPL: {ppl:.1f} | "
            f"ETA: {eta:.0f}s"
        )

    def finish(self):
        elapsed = time.time() - self.start_time
        if self.losses:
            print(f"\n{'='*60}")
            print(f"  Training abgeschlossen in {elapsed:.1f}s")
            print(f"  Bester Loss: {min(self.losses):.4f}")
            print(f"  Finale PPL:  {self.ppls[-1]:.1f}")
            print(f"{'='*60}\n")


# ---------------------------------------------------------------------------
# Hauptprogramm
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="TET Torch Transformer Training",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--size",         default="small",    choices=["nano", "small", "medium", "large"],
                        help="Modellgröße (default: small = ~10M Parameter)")
    parser.add_argument("--epochs",       default=20,         type=int,   help="Trainings-Epochen")
    parser.add_argument("--batch-size",   default=4,          type=int,   help="Batch-Größe")
    parser.add_argument("--lr",           default=3e-4,       type=float, help="Lernrate")
    parser.add_argument("--data",         default=None,                   help="Ordner mit Trainingsdaten")
    parser.add_argument("--mit-dialogen", action="store_true",            help="gespraeche.txt einschließen")
    parser.add_argument("--resume",       action="store_true",            help="Bestehendes Modell fortsetzen")
    parser.add_argument("--resume-from",  default=None,                    help="Checkpoint-Quelle für --resume; bleibt unverändert")
    parser.add_argument("--output",       default=None,                   help="Ausgabepfad (.pt Datei)")
    parser.add_argument("--merges",       default=500,        type=int,   help="BPE-Merges für Tokenizer")
    parser.add_argument("--quick-test",   action="store_true",            help="Schneller Test (5 Epochen, nano)")
    parser.add_argument("--compile",      action="store_true",            help="Modell mit torch.compile kompilieren")
    args = parser.parse_args()

    if args.quick_test:
        args.size = "nano"
        args.epochs = 5
        print("Schnell-Test-Modus: nano, 5 Epochen")

    # Import hier (PyTorch braucht einen Moment)
    try:
        from torch_transformer import TETTransformer, MODEL_CONFIGS, FORMAT
        from ki_engine_torch import count_parameters, format_parameter_count, get_device
        import torch
    except ImportError as error:
        print(f"Fehler beim Importieren: {error}")
        print("Stelle sicher, dass PyTorch installiert ist: pip install torch")
        sys.exit(1)

    device = get_device()
    print(f"\nGerät: {device}")

    if args.resume_from and not args.resume:
        parser.error("--resume-from benötigt zusätzlich --resume.")
    try:
        source_path, output_path = resolve_training_paths(
            size=args.size,
            output=args.output,
            resume=args.resume,
            resume_from=args.resume_from,
        )
    except (FileExistsError, FileNotFoundError, ValueError) as error:
        parser.error(str(error))
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Daten laden
    print("\nLade Trainingsdaten:")
    corpus = load_text_corpus(
        data_dir=args.data,
        include_dialogs=args.mit_dialogen,
    )

    # Modell erstellen oder laden
    if source_path is not None:
        print(f"\nVerwende Checkpoint als Trainingsbasis: {source_path}")
        model = TETTransformer.load(source_path, device=device)
    else:
        print(f"\nErstelle neues '{args.size}' Modell:")
        model = TETTransformer.from_text(corpus, size=args.size, num_merges=args.merges, device=device)

    # Dashboard
    from ki_engine_torch import count_parameters, format_parameter_count
    n_params = format_parameter_count(count_parameters(model.model))
    dashboard = TrainingDashboard(args.epochs, args.size, n_params)

    # Training
    try:
        model.train(
            corpus,
            epochs=args.epochs,
            batch_size=args.batch_size,
            learning_rate=args.lr,
            epoch_callback=dashboard.update,
        )
    except KeyboardInterrupt:
        print("\n\nTraining durch Benutzer unterbrochen.")

    dashboard.finish()

    # Modell speichern
    print(f"Speichere neues Kandidatenmodell: {output_path}")
    model.save_pt(output_path)

    if args.compile:
        print("\n--- torch.compile ---")
        model.compile()

    # Kurzer Inferenz-Test
    print("\n--- Generierungstest ---")
    prompts = ["Die KI", "Python ist", "Der Transformer"]
    for prompt in prompts:
        try:
            result = model.generate(prompt, max_new_tokens=40, temperature=0.7)
            print(f"  '{prompt}' → {result[:100]}")
        except Exception as error:
            print(f"  Fehler bei '{prompt}': {error}")

    print(f"\nOK Fertig! Modell in: {output_path}")
    print(f"\nNächste Schritte:")
    print(f"  1. Modell in ki.py als primäre Engine aktivieren")
    print(f"  2. Mehr Trainingsdaten in wissen.txt hinzufügen")
    print(f"  3. Größeres Modell trainieren: python train_torch.py --size medium")


if __name__ == "__main__":
    main()

