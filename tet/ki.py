import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from runtime_paths import user_data_path
from bilder import create_image
from ki_engine import Curriculum, GridWorld, Linear, LiveInput, QAgent, Sequential, SyntheticData, TrainingPipeline, Activation
from sprach_transformer import PureLanguageTransformer
from pc_steuerung import LEARNED_FILE, execute as execute_pc_command, known_site_url, normalize_natural_command
from core import selbst_impro

# Neues PyTorch-Modell (lazy importiert, damit ki.py ohne torch startet)
try:
    from torch_transformer import TETTransformer
    _TORCH_AVAILABLE = True
except ImportError:
    _TORCH_AVAILABLE = False


DATA_FILE = user_data_path("wissen.txt")
EXPANDED_DATA_FILE = user_data_path("wissen_2gb.txt")
MODEL_FILE = user_data_path("modell.json")
CONVERSATIONS_DIR = user_data_path("unterhaltungen")
DIALOGUE_FILE = user_data_path("gespraeche.txt")
TARGET_TRAINING_BYTES = 2 * 1024 * 1024 * 1024
CODE_EXTENSIONS = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".php", ".rb", ".swift", ".kt", ".sql", ".html", ".css", ".json", ".xml", ".sh", ".ps1"}
SEED = 7
TORCH_MODEL_FILE = user_data_path("engine_modelle", "tet_medium.pt")
_learned_entries = []
_learned_mtime = None
USB_ROOT = Path("D:/")
USB_STORAGE_ENABLED = USB_ROOT.exists() and not getattr(sys, "frozen", False)
MODEL_STORAGE = USB_ROOT / "ki_modelle" if USB_STORAGE_ENABLED else user_data_path("engine_modelle")
DATA_STORAGE = USB_ROOT / "ki_daten" if USB_STORAGE_ENABLED else user_data_path("engine_daten")
GAN_TRAINING_DATA = USB_ROOT / "gan_bilder" if USB_STORAGE_ENABLED else user_data_path("gan_bilder")
GAN_IMAGE_DIR = user_data_path("gan_text_ergebnisse")
IMAGE_COMMAND_PREFIXES = ("/bild ", "erstelle ein bild ", "erstelle ein bild von ", "zeichne ", "male ")


def candidate_checkpoint_path(source_path):
    source = Path(source_path)
    candidate_dir = source.parent / "candidates"
    timestamp = time.time_ns()
    candidate = candidate_dir / f"{source.stem}_{timestamp}{source.suffix}"
    while candidate.exists():
        timestamp += 1
        candidate = candidate_dir / f"{source.stem}_{timestamp}{source.suffix}"
    return candidate


QUESTION_STARTERS = (
    "wer ", "was ", "wie ", "wann ", "warum ", "wieso ", "weshalb ", "wo ", "woher ", "wohin ",
    "kannst du ", "könntest du ", "ist ", "sind ", "hast du ", "gibt es ",
)
SMALLTALK_WORDS = {
    "hallo", "hi", "hey", "moin", "servus", "danke", "dankeschön", "tschüss", "tschuess",
    "ciao", "willkommen", "super", "okay", "ok", "gut", "prima",
    "wer bist du", "was bist du", "wie heißt du", "wie heisst du",
}


def confirm_pc_action(action, command):
    try:
        answer = input(f"PC-Aktion '{action}' bestätigen: {command} (ja/nein) ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer in {"ja", "j", "yes", "y"}


def classify_intent(prompt):
    """Classifies local chat input without a cloud model or executing anything."""
    cleaned = prompt.strip()
    lower = cleaned.casefold()
    if not cleaned:
        return "leer"
    if lower.startswith(("/", "suche ", "such nach ", "google ")) or normalize_natural_command(cleaned):
        return "befehl"
    smalltalk_prompt = lower.rstrip("?!.,")
    if smalltalk_prompt in SMALLTALK_WORDS or any(smalltalk_prompt.startswith(f"{word} ") for word in SMALLTALK_WORDS):
        return "smalltalk"
    if cleaned.endswith("?") or lower.startswith(QUESTION_STARTERS):
        return "frage"
    return "aussage"


def smalltalk_response(prompt):
    lower = prompt.casefold().strip().rstrip("?!.,")
    if lower in {"hallo", "hi", "hey", "moin", "servus", "guten morgen", "guten tag"}:
        return "Hallo! Wie kann ich dir helfen?"
    if lower in {"danke", "danke dir", "vielen dank", "dankeschön"}:
        return "Gern geschehen!"
    if lower in {"tschüss", "tschuess", "ciao", "bis später", "bis spaeter", "auf wiedersehen"}:
        return "Bis später!"
    if lower in {"wie geht es dir", "wie gehts", "wie geht's"}:
        return "Mir geht es gut und ich bin bereit."
    if lower in {"wer bist du", "was bist du", "wie heißt du", "wie heisst du"}:
        return "Ich bin TET, eine lokale KI in diesem Projekt."
    if lower in {"ok", "okay", "gut", "super", "prima"}:
        return "Alles klar."
    return None


def is_tet_trigger(typed_characters):
    if len(typed_characters) < 3:
        return False
    return "".join(typed_characters[-3:]).casefold() == "tet"


def is_end_trigger(typed_characters):
    if len(typed_characters) < 4:
        return False
    return "".join(typed_characters[-4:]).casefold() == "ende"


def open_oberflaeche():
    subprocess.Popen(
        [sys.executable, "-m", "ui"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        start_new_session=True,
    )


def start_tet_listener(on_trigger=None, on_exit=None):
    try:
        from pynput import keyboard
    except ImportError:
        print("Globale tet-Erkennung nicht verfügbar. Installiere pynput mit: python -m pip install pynput")
        return None

    typed_characters = []
    launch_lock = threading.Lock()
    trigger_callback = on_trigger or open_oberflaeche

    def on_press(key):
        try:
            character = key.char
        except AttributeError:
            typed_characters.clear()
            return
        if not character or not character.isprintable():
            typed_characters.clear()
            return

        typed_characters.append(character.casefold())
        if len(typed_characters) > 4:
            del typed_characters[:-4]

        if is_end_trigger(typed_characters):
            if on_exit is not None:
                on_exit()
            return False

        if is_tet_trigger(typed_characters):
            with launch_lock:
                trigger_callback()
            typed_characters.clear()

    listener = keyboard.Listener(on_press=on_press)
    listener.start()
    return listener


def softmax(values):
    peak = max(values)
    exps = [math.exp(value - peak) for value in values]
    total = sum(exps)
    return [value / total for value in exps]


def tanh_derivative(value):
    return 1.0 - value * value


DEFAULT_HIDDEN_SIZE = 512
DEFAULT_SEQUENCE_LENGTH = 128


class EigeneKI:
    def __init__(self, vocab, hidden_size=DEFAULT_HIDDEN_SIZE, learning_rate=0.006):
        self.vocab = vocab
        self.index = {char: number for number, char in enumerate(vocab)}
        self.hidden_size = hidden_size
        self.learning_rate = learning_rate
        random.seed(SEED)
        scale = 0.08
        size = len(vocab)
        self.embedding = [[random.uniform(-scale, scale) for _ in range(hidden_size)] for _ in vocab]
        self.recurrent = [[random.uniform(-scale, scale) for _ in range(hidden_size)] for _ in range(hidden_size)]
        self.output = [[random.uniform(-scale, scale) for _ in range(size)] for _ in range(hidden_size)]
        self.bias = [0.0] * size

    def next_distribution(self, character, previous_hidden):
        character_vector = self.embedding[self.index[character]]
        hidden = []
        for row in range(self.hidden_size):
            value = character_vector[row]
            value += sum(self.recurrent[col][row] * previous_hidden[col] for col in range(self.hidden_size))
            hidden.append(math.tanh(value))
        logits = [self.bias[col] + sum(hidden[row] * self.output[row][col] for row in range(self.hidden_size)) for col in range(len(self.vocab))]
        return hidden, softmax(logits)

    def train(self, text, epochs=50, sequence_length=DEFAULT_SEQUENCE_LENGTH, target_errors=100, stop_event=None, on_epoch_end=None):
        if len(text) < 3:
            raise ValueError("wissen.txt braucht mindestens drei Zeichen.")
        rng = random.Random(SEED)
        for epoch in range(epochs):
            if stop_event is not None and stop_event.is_set():
                break
            total_loss = 0.0
            starts = list(range(0, len(text) - 2, sequence_length))
            rng.shuffle(starts)
            for start in starts:
                if stop_event is not None and stop_event.is_set():
                    break
                sample = text[start:start + sequence_length + 1]
                hidden_states = [[0.0] * self.hidden_size]
                probabilities = []
                targets = []
                for position in range(len(sample) - 1):
                    hidden, distribution = self.next_distribution(sample[position], hidden_states[-1])
                    hidden_states.append(hidden)
                    probabilities.append(distribution)
                    targets.append(self.index[sample[position + 1]])
                    total_loss -= math.log(max(distribution[targets[-1]], 1e-12))

                output_gradient = [[0.0] * len(self.vocab) for _ in range(self.hidden_size)]
                recurrent_gradient = [[0.0] * self.hidden_size for _ in range(self.hidden_size)]
                embedding_gradient = [[0.0] * self.hidden_size for _ in self.vocab]
                bias_gradient = [0.0] * len(self.vocab)
                hidden_error = [0.0] * self.hidden_size

                for position in range(len(probabilities) - 1, -1, -1):
                    distribution = probabilities[position][:]
                    distribution[targets[position]] -= 1.0
                    hidden = hidden_states[position + 1]
                    previous_hidden = hidden_states[position]
                    for row in range(self.hidden_size):
                        for column in range(len(self.vocab)):
                            output_gradient[row][column] += hidden[row] * distribution[column]
                    for column in range(len(self.vocab)):
                        bias_gradient[column] += distribution[column]

                    new_hidden_error = [0.0] * self.hidden_size
                    for row in range(self.hidden_size):
                        raw_error = hidden_error[row]
                        raw_error += sum(self.output[row][column] * distribution[column] for column in range(len(self.vocab)))
                        raw_error *= tanh_derivative(hidden[row])
                        embedding_gradient[self.index[sample[position]]][row] += raw_error
                        for column in range(self.hidden_size):
                            recurrent_gradient[column][row] += previous_hidden[column] * raw_error
                            new_hidden_error[column] += self.recurrent[column][row] * raw_error
                    hidden_error = new_hidden_error

                rate = self.learning_rate
                for gradient_group in (output_gradient, recurrent_gradient, embedding_gradient):
                    for gradient_row in gradient_group:
                        for index, value in enumerate(gradient_row):
                            gradient_row[index] = max(-1.0, min(1.0, value))
                for index, value in enumerate(bias_gradient):
                    bias_gradient[index] = max(-1.0, min(1.0, value))
                for row in range(self.hidden_size):
                    for column in range(len(self.vocab)):
                        self.output[row][column] -= rate * output_gradient[row][column]
                    for column in range(self.hidden_size):
                        self.recurrent[column][row] -= rate * recurrent_gradient[column][row]
                for character in range(len(self.vocab)):
                    for row in range(self.hidden_size):
                        self.embedding[character][row] -= rate * embedding_gradient[character][row]
                    self.bias[character] -= rate * bias_gradient[character]
                time.sleep(0)  # GIL kurz an andere Threads (z. B. die GUI) abgeben, ohne das Training spürbar zu bremsen
            if epoch == 0 or (epoch + 1) % 5 == 0 or epoch == epochs - 1:
                average = total_loss / max(len(text), 1)
                errors = self.count_errors(text)
                print(f"Epoche {epoch + 1:>3}/{epochs} | Verlust: {average:.4f} | Fehler: {errors}")
            if on_epoch_end is not None:
                on_epoch_end()
            if epoch == 0 or (epoch + 1) % 5 == 0 or epoch == epochs - 1:
                if errors <= target_errors:
                    print(f"Ziel erreicht: nur noch {errors} Fehler (maximal {target_errors}).")
                    break

    def count_errors(self, text):
        hidden = [0.0] * self.hidden_size
        errors = 0
        for position in range(len(text) - 1):
            character = text[position]
            target = text[position + 1]
            hidden, distribution = self.next_distribution(character, hidden)
            prediction = self.vocab[max(range(len(distribution)), key=distribution.__getitem__)]
            errors += prediction != target
        return errors

    def generate(self, prompt, length=180, temperature=0.8):
        hidden = [0.0] * self.hidden_size
        result = prompt
        for character in prompt:
            if character in self.index:
                hidden, _ = self.next_distribution(character, hidden)
        character = prompt[-1] if prompt and prompt[-1] in self.index else self.vocab[0]
        for _ in range(length):
            hidden, distribution = self.next_distribution(character, hidden)
            adjusted = softmax([math.log(max(value, 1e-12)) / max(temperature, 0.05) for value in distribution])
            character = random.choices(self.vocab, weights=adjusted, k=1)[0]
            result += character
        return result

    def save(self, path=None, overwrite=False):
        target_path = Path(path) if path is not None else MODEL_FILE
        if target_path.resolve() == MODEL_FILE.resolve() and target_path.exists():
            raise PermissionError("Das ursprüngliche RNN-Modell ist schreibgeschützt.")
        if target_path.exists() and (not overwrite or target_path.parent.name != "candidates"):
            raise FileExistsError(f"RNN-Checkpoint existiert bereits und wird nicht überschrieben: {target_path}")
        payload = json.dumps(self.__dict__, ensure_ascii=True)
        temporary_path = None
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=target_path.parent,
                prefix=f".{target_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_file.write(payload)
                temporary_path = Path(temporary_file.name)
            os.replace(temporary_path, target_path)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    @classmethod
    def load(cls, path=None):
        source_path = Path(path) if path is not None else MODEL_FILE
        raw = json.loads(source_path.read_text(encoding="utf-8"))
        model = cls(raw["vocab"], raw["hidden_size"], raw["learning_rate"])
        for key in ("embedding", "recurrent", "output", "bias"):
            setattr(model, key, raw[key])
        return model


def read_code_corpus(folder):
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"Ordner nicht gefunden: {root}")

    ignored_directories = {".git", ".venv", "venv", "__pycache__", "node_modules"}
    files = [
        path for path in root.rglob("*")
        if path.is_file()
        and path.name != MODEL_FILE.name
        and not ignored_directories.intersection(path.parts)
        and (path.suffix.lower() in CODE_EXTENSIONS or path.name.lower() == "dockerfile")
    ]
    parts = []
    for path in sorted(files):
        try:
            source = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if source.strip():
            parts.append(f"\n--- DATEI: {path.name} ---\n{source}\n")
    if not parts:
        raise ValueError("Im Ordner wurden keine lesbaren Quelldateien gefunden.")
    return "".join(parts), len(files)


# Helper to get a random GAN-generated image path
def get_random_gan_image():
    if not GAN_IMAGE_DIR.is_dir():
        return None
    images = [p for p in GAN_IMAGE_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg"}]
    if not images:
        return None
    return random.choice(images)


def load_primary_model(fallback_to_legacy=True):
    """Lädt die primäre lokale Engine: PyTorch-Transformer zuerst, dann Legacy-RNN als Fallback."""
    candidate_list = []
    try:
        from core.modelle import QWEN_ID, waehle_modell

        auswahl = waehle_modell("standard")
        if auswahl.get("modell_id") == QWEN_ID and auswahl.get("pfad"):
            from qwen_model import QwenLocalModel

            model = QwenLocalModel.load(auswahl["pfad"])
            print(f"Primäre Engine aktiv: {QWEN_ID} ({auswahl['pfad']})")
            return model
        if auswahl.get("pfad"):
            candidate_list.append(Path(auswahl["pfad"]))
        elif auswahl.get("quelle") == "überschreibung":
            candidate_list = []
        else:
            candidate_list.append(TORCH_MODEL_FILE)
    except Exception:
        candidate_list.append(TORCH_MODEL_FILE)

    if _TORCH_AVAILABLE:
        for candidate in dict.fromkeys(candidate_list):
            if not candidate.is_file():
                continue
            try:
                from ki_engine_torch import get_device
                model = TETTransformer.load(candidate, device=get_device())
                print(f"Primäre Engine aktiv: {candidate}")
                return model
            except Exception as error:
                print(f"Torch-Checkpoint {candidate} konnte nicht geladen werden ({error}); versuche Fallback.")

    if fallback_to_legacy and MODEL_FILE.exists():
        try:
            legacy_model = EigeneKI.load()
            print(f"Fallback auf Legacy-RNN aktiv: {MODEL_FILE}")
            return legacy_model
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
            print(f"Legacy-RNN konnte nicht geladen werden ({error}).")
    return None


def qwen_tool_decision(prompt):
    """Liefert höchstens einen strukturierten Toolvorschlag des ausdrücklich gewählten Qwen-Modells."""
    from core.modelle import QWEN_ID, lese_override

    if lese_override() != QWEN_ID:
        return None
    model = load_primary_model(fallback_to_legacy=False)
    if getattr(model, "model_id", None) != "qwen2.5-0.5b-instruct":
        return None
    return model.decide(prompt)


def build_extended_training_corpus(target_bytes=TARGET_TRAINING_BYTES, output_path=None, roots=None):
    """Sammelt lokales Wissen und Code zu einem Lernkorpus und erweitert es bis zur Zielgröße."""
    if output_path is None:
        output_path = EXPANDED_DATA_FILE
    default_roots = [DATA_FILE, Path("code_daten"), Path("unterhaltungen"), Path("gelernt.txt"), Path("gespraeche.txt")]
    roots = roots or default_roots
    files = []
    seen = set()
    for root in roots:
        if root is None:
            continue
        root = Path(root)
        if not root.exists():
            continue
        candidates = [root] if root.is_file() else sorted(root.rglob("*"))
        for candidate in candidates:
            if not candidate.is_file():
                continue
            if candidate.name in {MODEL_FILE.name, ".DS_Store"}:
                continue
            suffix = candidate.suffix.lower()
            if suffix in {".pt", ".bin", ".zip", ".exe", ".dll", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}:
                continue
            if suffix not in {"", ".txt", ".md", ".json", ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".php", ".rb", ".swift", ".kt", ".sql", ".html", ".css", ".xml", ".sh", ".ps1", ".yaml", ".yml"} and candidate.name.lower() not in {"dockerfile", "readme", "readme.md"}:
                continue
            if candidate.resolve() not in seen:
                seen.add(candidate.resolve())
                files.append(candidate)

    chunks = []
    for path in files:
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not content.strip():
            continue
        chunks.append(f"\n--- DATEI: {path.name} ---\n{content}\n")

    if not chunks:
        raise ValueError("Keine Textdateien für das Lernkorpus gefunden.")

    corpus = ""
    total_bytes = 0
    index = 0
    while total_bytes < target_bytes:
        if index >= len(chunks):
            index = 0
        chunk = chunks[index]
        encoded = chunk.encode("utf-8")
        remaining = target_bytes - total_bytes
        if len(encoded) > remaining:
            corpus += chunk.encode("utf-8")[:remaining].decode("utf-8", errors="ignore")
            total_bytes = target_bytes
            break
        corpus += chunk
        total_bytes += len(encoded)
        index += 1

    if output_path is not None:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(corpus, encoding="utf-8")

    return total_bytes


def build_model(corpus_path=None, epochs=50, target_errors=100, hidden_size=DEFAULT_HIDDEN_SIZE, save_on_interrupt=True, stop_event=None, include_dialogue=False, output_path=None):
    learned_text = LEARNED_FILE.read_text(encoding="utf-8") if LEARNED_FILE.exists() else ""
    dialogue_text = DIALOGUE_FILE.read_text(encoding="utf-8") if include_dialogue and DIALOGUE_FILE.exists() else ""
    if corpus_path:
        text, file_count = read_code_corpus(corpus_path)
        print(f"Code-Korpus: {file_count} Dateien")
    else:
        if not EXPANDED_DATA_FILE.exists() or EXPANDED_DATA_FILE.stat().st_size < TARGET_TRAINING_BYTES:
            print(f"Erweitere Lernkorpus auf ~{TARGET_TRAINING_BYTES / (1024 ** 3):.1f} GiB ...")
            build_extended_training_corpus(output_path=EXPANDED_DATA_FILE)
        text = EXPANDED_DATA_FILE.read_text(encoding="utf-8")
    text += "\n" + learned_text + "\n" + dialogue_text
    vocabulary = sorted(set(text))
    print(f"Trainiere Modell ({hidden_size} Neuronen) auf {len(text)} Zeichen und {len(vocabulary)} Zeichenarten ...")
    checkpoint_path = Path(output_path) if output_path is not None else candidate_checkpoint_path(MODEL_FILE)
    if checkpoint_path.resolve() == MODEL_FILE.resolve() and MODEL_FILE.exists():
        raise ValueError("Das Originalmodell ist schreibgeschützt; verwende einen separaten Kandidatenpfad.")
    if checkpoint_path.exists() and checkpoint_path.parent.name != "candidates":
        raise FileExistsError(f"Nur vorhandene Kandidaten dürfen fortgesetzt werden: {checkpoint_path}")
    source_path = checkpoint_path if checkpoint_path.is_file() else MODEL_FILE
    if source_path.is_file():
        existing_model = EigeneKI.load(source_path)
        if existing_model.vocab == vocabulary and getattr(existing_model, "hidden_size", DEFAULT_HIDDEN_SIZE) == hidden_size:
            model = existing_model
            print(f"Setze vorhandenes Modell ({hidden_size} Neuronen) fort: {source_path}")
        else:
            model = EigeneKI(vocabulary, hidden_size=hidden_size)
            print(f"Vokabular oder Modellgröße geändert: starte ein neues Modell ({hidden_size} Neuronen).")
    else:
        model = EigeneKI(vocabulary, hidden_size=hidden_size)
    def save_epoch_checkpoint():
        model.save(checkpoint_path, overwrite=checkpoint_path.exists())
        print(f"Kandidaten-Checkpoint nach der Epoche gespeichert: {checkpoint_path}")

    try:
        model.train(
            text,
            epochs=epochs,
            sequence_length=DEFAULT_SEQUENCE_LENGTH,
            target_errors=target_errors,
            stop_event=stop_event,
            on_epoch_end=save_epoch_checkpoint,
        )
    except KeyboardInterrupt:
        print("\nTraining unterbrochen. Speichere bisherigen Stand als Checkpoint...")
        model.save(checkpoint_path, overwrite=checkpoint_path.exists())
        print(f"Kandidaten-Checkpoint wurde in {checkpoint_path} gesichert.")
        if save_on_interrupt:
            return model
        raise
    model.save(checkpoint_path, overwrite=checkpoint_path.exists())
    print(f"Kandidaten-Modell gespeichert in {checkpoint_path}; Original bleibt unverändert.")
    return model


def continuous_train(corpus_path, epochs=1, target_errors=0, pause_seconds=5, include_dialogue=False):
    print("Dauertraining gestartet. Mit Strg+C sauber beenden.")
    cycle = 0
    output_path = candidate_checkpoint_path(MODEL_FILE)
    try:
        while True:
            cycle += 1
            print(f"\nTrainingsdurchlauf {cycle}")
            build_model(
                corpus_path,
                epochs=epochs,
                target_errors=target_errors,
                save_on_interrupt=False,
                include_dialogue=include_dialogue,
                output_path=output_path,
            )
            if pause_seconds > 0:
                print(f"Nächster Trainingsdurchlauf in {pause_seconds:.0f}s.")
                time.sleep(pause_seconds)
            else:
                print("Nächster Trainingsdurchlauf startet sofort.")
    except KeyboardInterrupt:
        print(f"\nDauertraining nach {cycle} Durchläufen beendet. Der letzte Checkpoint bleibt gespeichert.")


def generate_text(prompt, length=180, temperature=0.7):
    try:
        model = load_primary_model(fallback_to_legacy=True)
    except Exception as error:
        return f"Modell konnte nicht geladen werden: {error}"
    if model is None:
        return "Kein Modell vorhanden. Starte zuerst: python ki.py train oder python train_torch.py --size medium"
    try:
        if hasattr(model, "generate") and hasattr(model, "size"):
            generated = model.generate(prompt, max_new_tokens=length, temperature=temperature, top_p=0.9)
        else:
            generated = model.generate(prompt, length=length, temperature=temperature)
        if getattr(model, "model_id", None) == "qwen2.5-0.5b-instruct":
            return generated
        continuation = generated[len(prompt):]
        words = re.findall(r"[A-Za-zÄÖÜäöüß]{3,}", continuation)
        corpus = EXPANDED_DATA_FILE.read_text(encoding="utf-8").lower() if EXPANDED_DATA_FILE.exists() else DATA_FILE.read_text(encoding="utf-8").lower() if DATA_FILE.exists() else ""
        known_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß]{3,}", corpus))
        known_ratio = sum(word.lower() in known_words for word in words) / max(len(words), 1)
        if len(continuation.strip()) >= 24 and (len(words) < 3 or known_ratio < 0.25):
            return "Keine verlässliche lokale Fortsetzung gefunden. Der eigene Korpus enthält dafür noch zu wenige passende Sprachmuster."
        return generated
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        return f"Modell konnte nicht geladen werden: {error}"


def _build_language_corpus():
    sections = []
    if DATA_FILE.exists():
        sections.append(("GRUNDWISSEN", DATA_FILE.read_text(encoding="utf-8").strip()))
    if LEARNED_FILE.exists():
        sections.append(("BESTÄTIGTES WISSEN", LEARNED_FILE.read_text(encoding="utf-8").strip()))

    if DIALOGUE_FILE.exists():
        dialogue = DIALOGUE_FILE.read_text(encoding="utf-8")
        pairs = re.findall(r"Benutzer:\s*(.*?)\s*\nKI:\s*(.*?)(?=\nBenutzer:|\Z)", dialogue, re.DOTALL)
        unique_pairs = []
        seen_pairs = set()
        for question, answer in pairs:
            question = re.sub(r"\s+", " ", question).strip()
            answer = re.sub(r"\s+", " ", answer).strip()
            pair_key = (question.casefold(), answer.casefold())
            if question and answer and pair_key not in seen_pairs:
                seen_pairs.add(pair_key)
                unique_pairs.append((question, answer))
        unique_pairs = unique_pairs[-80:]
        dialogue_lines = [f"Frage: {question}\nAntwort: {answer}" for question, answer in unique_pairs]
        if dialogue_lines:
            sections.append(("BESTÄTIGTE DIALOGMUSTER", "\n\n".join(dialogue_lines)))

    corpus = "\n\n".join(
        f"--- {title} ---\n{content}"
        for title, content in sections
        if content
    )
    if len(corpus) < 2:
        raise ValueError("Für das Sprachtraining wurden keine lokalen Texte gefunden.")
    return corpus


def build_sprach_model(epochs=20, width=128, depth=2, block_size=96, hidden_width=None, checkpoint=None, output_checkpoint=None, save_on_interrupt=True, stop_event=None, epoch_callback=None):
    corpus = _build_language_corpus()
    source_checkpoint = Path(checkpoint) if checkpoint else MODEL_STORAGE / "sprach_transformer.json"
    output_path = Path(output_checkpoint) if output_checkpoint else (
        candidate_checkpoint_path(source_checkpoint) if source_checkpoint.is_file() else source_checkpoint
    )
    if source_checkpoint.is_file() and output_path.resolve() == source_checkpoint.resolve():
        raise ValueError("Das vorhandene Transformer-Modell ist schreibgeschützt; speichere in einen separaten Kandidatenpfad.")
    if output_path.exists():
        raise FileExistsError(f"Kandidaten-Checkpoint existiert bereits und wird nicht überschrieben: {output_path}")

    model = None
    expected_hidden = hidden_width or (width * 2)
    if source_checkpoint.is_file():
        try:
            existing_model = PureLanguageTransformer.load(source_checkpoint)
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
            print(f"Originalcheckpoint konnte nicht geladen werden ({error}); trainiere in einen separaten Kandidaten.")
        else:
            if (getattr(existing_model, "width", 16) == width and
                getattr(existing_model, "depth", 1) == depth and
                getattr(existing_model, "block_size", 64) == block_size and
                getattr(existing_model, "hidden_width", getattr(existing_model, "width", 16) * 2) == expected_hidden):
                probe_text = corpus[: min(len(corpus), max(64, block_size * 4))].strip()
                probe_loss = float("inf")
                if len(probe_text) >= 2:
                    try:
                        probe_loss = existing_model.next_token_loss(probe_text)
                    except (ValueError, ZeroDivisionError, OverflowError) as error:
                        print(f"Checkpoint-Probe fehlerhaft ({error}); starte neu.")
                    else:
                        print(f"Probeverlust des Checkpoints: {probe_loss:.4f}")
                if not math.isfinite(probe_loss) or probe_loss > 8.0:
                    raise ValueError(
                        f"Originalcheckpoint bleibt unverändert: Probeverlust {probe_loss:.4f} liegt über dem Grenzwert 8.0."
                    )
                else:
                    model = existing_model
                    print(f"Verwende Originalcheckpoint als Trainingsbasis: {source_checkpoint}")
            else:
                print(f"Modellkonfiguration geändert: starte neuen Sprachtransformer (Breite {width} Neuronen, Feed-Forward {expected_hidden} Neuronen, Tiefe {depth}, Block {block_size}).")
    if model is None:
        model = PureLanguageTransformer.from_text(corpus, width=width, depth=depth, block_size=block_size, hidden_width=hidden_width)
        print(f"Trainiere Sprachtransformer (Breite {width} Neuronen, Feed-Forward {expected_hidden} Neuronen, Tiefe {depth}, Block {block_size}) auf {len(corpus)} Zeichen mit robustem Subword-Tokenizer ...")
    try:
        loss = model.train(corpus, epochs=epochs, block_size=block_size, stop_event=stop_event, epoch_callback=epoch_callback)
    except KeyboardInterrupt:
        print("\nTraining unterbrochen. Speichere bisherigen Stand als Checkpoint...")
        model.save(output_path)
        print(f"Kandidaten-Checkpoint wurde in {output_path} gesichert.")
        if save_on_interrupt:
            return model
        raise
    model.save(output_path)
    print(f"Transformer-Kandidat gespeichert: {output_path} | Epoche: {model.epoch} | Verlust: {loss:.4f}; Original blieb unverändert.")
    return model


def sprach_generate(prompt, length=120, temperature=0.8, checkpoint=None):
    checkpoint = Path(checkpoint) if checkpoint else MODEL_STORAGE / "sprach_transformer.json"
    if not checkpoint.is_file():
        return "Kein Sprachtransformer-Modell vorhanden. Trainiere zuerst mit: python ki.py sprach-train"
    try:
        model = PureLanguageTransformer.load(checkpoint)
        generated = model.generate(prompt, length=length, temperature=temperature, seed=SEED)
        continuation = generated[len(prompt):]
        words = re.findall(r"[A-Za-zÄÖÜäöüß]{3,}", continuation)
        corpus = _build_language_corpus().lower()
        known_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß]{3,}", corpus))
        known_ratio = sum(word.lower() in known_words for word in words) / max(len(words), 1)
        if len(continuation.strip()) >= 24 and (len(words) < 3 or known_ratio < 0.25):
            return "Keine verlässliche lokale Fortsetzung gefunden. Trainiere den Transformer mit mehr passenden Beispielen."
        return generated
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        return f"Sprachtransformer-Fehler: {error}"


# ---------------------------------------------------------------------------
# PyTorch Transformer (neue, leistungsfähige Engine)
# ---------------------------------------------------------------------------

def build_torch_model(
    size="small",
    epochs=20,
    batch_size=4,
    learning_rate=3e-4,
    corpus_path=None,
    include_dialogue=False,
    stop_event=None,
    epoch_callback=None,
    checkpoint=None,
    output_checkpoint=None,
):
    """Trainiert den neuen PyTorch-Transformer."""
    if not _TORCH_AVAILABLE:
        print("PyTorch nicht verfügbar. Installiere: pip install torch")
        return None
    from ki_engine_torch import get_device
    corpus = _build_language_corpus()
    if corpus_path:
        code_text, file_count = read_code_corpus(corpus_path)
        corpus = corpus + "\n\n" + code_text
        print(f"Code-Korpus: {file_count} Dateien")
    if include_dialogue and DIALOGUE_FILE.exists():
        corpus += "\n\n" + DIALOGUE_FILE.read_text(encoding="utf-8")

    source_path = Path(checkpoint) if checkpoint else TORCH_MODEL_FILE
    output_path = Path(output_checkpoint) if output_checkpoint else (
        candidate_checkpoint_path(source_path) if source_path.is_file() else source_path
    )
    if source_path.is_file() and output_path.resolve() == source_path.resolve():
        raise ValueError("Das vorhandene Torch-Modell ist schreibgeschützt; verwende einen separaten Kandidatenpfad.")
    if output_path.exists():
        raise FileExistsError(f"Kandidaten-Checkpoint existiert bereits und wird nicht überschrieben: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    device = get_device()
    if source_path.is_file():
        try:
            model = TETTransformer.load(source_path, device=device)
            print(f"Verwende vorhandenes Torch-Modell als Trainingsbasis: {source_path}")
        except Exception as error:
            print(f"Konnte Ausgangscheckpoint nicht laden ({error}), erstelle einen Kandidaten neu.")
            model = TETTransformer.from_text(corpus, size=size, device=device)
    else:
        model = TETTransformer.from_text(corpus, size=size, device=device)

    try:
        model.train(
            corpus,
            epochs=epochs,
            batch_size=batch_size,
            learning_rate=learning_rate,
            stop_event=stop_event,
            epoch_callback=epoch_callback,
        )
    except KeyboardInterrupt:
        print("\nTraining unterbrochen. Speichere Checkpoint...")
        model.save_pt(output_path)
        return model

    model.save_pt(output_path)
    print(f"Torch-Kandidatenmodell gespeichert: {output_path}; Original blieb unverändert.")
    return model


def torch_generate(prompt, max_new_tokens=150, temperature=0.8, top_p=0.9, checkpoint=None):
    """Generiert Text mit dem Modell. Weicht bei fehlendem PyTorch oder Checkpoint auf den bibliotheksfreien Transformer aus."""
    if not _TORCH_AVAILABLE:
        try:
            from core.modelle import QWEN_ID, lese_override
            if lese_override() == QWEN_ID:
                return "Qwen benötigt PyTorch. Installiere die passende PyTorch-Version und requirements-qwen.txt."
        except Exception:
            pass
        print("[Hinweis] PyTorch nicht aktiv. Verwende den bibliotheksfreien Sprachtransformer:")
        return sprach_generate(prompt, length=max_new_tokens, temperature=temperature)
    if checkpoint is None:
        try:
            model = load_primary_model(fallback_to_legacy=False)
        except Exception as error:
            return f"Modell konnte nicht geladen werden: {error}"
        if model is not None:
            return model.generate(
                prompt,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
                top_p=top_p,
            )
        print("[Hinweis] Kein Checkpoint gefunden. Weiche auf den Sprachtransformer aus:")
        return sprach_generate(prompt, length=max_new_tokens, temperature=temperature)
    try:
        model_path = Path(checkpoint)
        if model_path.is_dir():
            from qwen_model import QwenLocalModel

            model = QwenLocalModel.load(model_path)
        else:
            from ki_engine_torch import get_device

            model = TETTransformer.load(model_path, device=get_device())
        return model.generate(prompt, max_new_tokens=max_new_tokens, temperature=temperature, top_p=top_p)
    except Exception as error:
        return f"Torch-Modell-Fehler: {error}"



def _parse_learned_entries(content):
    pattern = re.compile(r"^---\s*(?:GEPRÜFT[^:]*|GELERNT):\s*(.+?)\s*---$", re.MULTILINE)
    matches = list(pattern.finditer(content))
    entries = []
    for i, match in enumerate(matches):
        title = match.group(1).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        body = content[start:end].strip()
        entries.append({"title": title, "body": body})
    return entries


def _mit_quelle(text, quelle):
    """Hängt einen nachvollziehbaren Quellen-Tag an eine lokale Retrieval-Antwort an."""
    if not text or "[Quelle:" in text:
        return text
    return f"{text} [Quelle: {quelle}]"


def _looks_like_noise(text):
    """Erkennt absichtliche oder zufällige Zeichenfolgen, die kein lokales Wissens-Scan wert sind."""
    lower = text.casefold()
    keyboard_noise = (
        "asdfghjkl",
        "qwertyuiop",
        "zxcvbnm",
        "poiuytrewq",
        "lkjhgfdsa",
        "mnbvcxz",
        "qazwsxedc",
    )
    if any(pattern in lower for pattern in keyboard_noise):
        return True

    words = [word for word in re.findall(r"[A-Za-zÄÖÜäöüß]+", text) if len(word) >= 3]
    if not words:
        return False
    if len(words) >= 2 and all(len(word) >= 6 and not re.search(r"[aeiouyäöü]", word.casefold()) for word in words):
        return True
    return False


def learned_answer(prompt):
    if _looks_like_noise(prompt):
        return None

    # 1. Persönliches Fakten-Gedächtnis prüfen (z.B. "Wer bin ich?", "Was mag ich?")
    try:
        from gedaechtnis import beantworte_profil_frage
        profil_ans = beantworte_profil_frage(prompt)
        if profil_ans:
            return _mit_quelle(profil_ans, "gedaechtnis.json")
    except Exception:
        pass

    # 2. Reines Python Vektor-Gedächtnis (Kosinus-Ähnlichkeit auf Wissen & Fakten)
    wissensfrage = "?" in prompt or re.match(
        r"^\s*(?:was|wer|wie|wo|wann|warum|wieso|weshalb|welche|welcher|welches|erkläre|erklär|beschreibe|nenne|zeige)\b",
        prompt,
        re.IGNORECASE,
    )
    if wissensfrage:
        try:
            from tools.vektor_gedaechtnis import finde_semantische_antwort
            vektor_ans = finde_semantische_antwort(prompt)
            if vektor_ans:
                return vektor_ans
        except Exception:
            pass

    global _learned_entries, _learned_mtime
    words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", prompt.lower()))
    ignored = {
        "was", "ist", "sind", "wie", "wer", "wo", "warum", "wieso", "weshalb", "wann", "welche", "welcher", "welches",
        "über", "bitte", "erkläre", "erklär", "sag", "sage", "zeig", "zeige", "gib",
        "mir", "mich", "dich", "dir", "du", "ich", "wir", "ihr", "sie", "er", "es", "uns", "euch", "sich",
        "der", "die", "das", "den", "dem", "des", "ein", "eine", "einer", "eines", "einem", "einen",
        "und", "oder", "aber", "denn", "doch", "sondern", "weil", "dass", "wenn", "als", "also", "damit",
        "in", "an", "auf", "für", "mit", "von", "zu", "bei", "nach", "aus", "um", "durch", "gegen", "ohne", "unter", "vor", "zwischen",
        "nicht", "auch", "noch", "schon", "nur", "sehr", "mal", "ja", "nein", "so", "dann", "jetzt",
        "hast", "habe", "habt", "haben", "hat", "kann", "kannst", "können", "könnt",
        "soll", "sollst", "sollen", "muss", "musst", "müssen", "will", "willst", "wollen", "wird", "werden", "war", "waren",
    }
    search_words = words - ignored
    if not search_words:
        return None
    if _looks_like_noise(prompt):
        return None

    if LEARNED_FILE.exists():
        current_mtime = LEARNED_FILE.stat().st_mtime_ns
        if current_mtime != _learned_mtime:
            content = LEARNED_FILE.read_text(encoding="utf-8")
            _learned_entries = _parse_learned_entries(content)
            _learned_mtime = current_mtime

        best_entry = None
        best_score = 0
        for entry in _learned_entries:
            title_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", entry["title"].lower()))
            body_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", entry["body"].lower()))
            score = (len(search_words & title_words) * 3) + len(search_words & body_words)
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry and best_score >= 2:
            lines = [line.strip() for line in best_entry["body"].splitlines() if line.strip()]
            sources = [
                line.split(": ", 1)[1].strip()
                for line in lines
                if re.match(r"^Quelle(?:\s+\d+)?\s*\([^)]*\):\s*", line, re.IGNORECASE)
            ]
            if not sources:
                sources = lines
            if sources:
                answer = f"Das Thema ist {best_entry['title']}. {sources[0]}"
                if len(sources) > 1 and sources[1] != sources[0]:
                    answer += f" Weitere Angabe: {sources[1]}"
                return _mit_quelle(answer, LEARNED_FILE.name)

    if DATA_FILE.exists():
        wissen_lines = [line.strip() for line in DATA_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
        best_wissen = None
        best_w_score = 0
        for line in wissen_lines:
            line_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", line.lower()))
            score = len(search_words & line_words)
            if score > best_w_score:
                best_w_score = score
                best_wissen = line
        if best_wissen and best_w_score >= 2:
            return _mit_quelle(best_wissen, DATA_FILE.name)

    return None


def route_prompt(prompt):
    """Wählt ausschließlich zwischen lokalem Gedächtnis und bestätigtem Lernen."""
    local_answer = learned_answer(prompt)
    if local_answer:
        return "gedaechtnis", local_answer
    return "lernen_nach_bestaetigung", None


def format_response(text):
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "Dazu habe ich momentan keine passende Antwort."
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?":
        text += "."
    return text


LANGUAGE_WORDS = {
    "Deutsch": {"der", "die", "das", "und", "ist", "ein", "eine", "nicht", "mit", "für"},
    "Englisch": {"the", "and", "is", "a", "an", "of", "to", "not", "with", "for"},
    "Französisch": {"le", "la", "les", "et", "est", "un", "une", "des", "avec", "pour"},
}


def text_words(text):
    return re.findall(r"[a-zA-ZäöüÄÖÜß]+", text.lower())


def detect_language(text):
    words = text_words(text)
    scores = {language: sum(word in markers for word in words) for language, markers in LANGUAGE_WORDS.items()}
    language, score = max(scores.items(), key=lambda item: item[1], default=("Unbekannt", 0))
    return language if score else "Unbekannt"


def analyze_text(text):
    words = text_words(text)
    sentences = [part.strip() for part in re.split(r"[.!?]+", text) if part.strip()]
    unique_words = len(set(words))
    chars = len(text)
    avg_word_len = sum(len(w) for w in words) / max(len(words), 1)
    read_seconds = max(1, round((len(words) / 200) * 60))
    return (
        f"Sprache: {detect_language(text)} | Zeichen: {chars} | Wörter: {len(words)} | "
        f"Sätze: {len(sentences)} | Verschiedene Wörter: {unique_words} | "
        f"Ø Wortlänge: {avg_word_len:.1f} | Lesezeit: ~{read_seconds}s"
    )


def summarize_text(text, sentence_limit=2):
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]
    if not sentences:
        return "Kein zusammenfassbarer Text gefunden."
    return "Zusammenfassung: " + " ".join(sentences[:sentence_limit])


def find_connections(text):
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]
    if len(sentences) < 2:
        return "Für Zusammenhänge brauche ich mindestens zwei Sätze."
    connections = []
    for index, sentence in enumerate(sentences):
        current = set(text_words(sentence))
        for other_index in range(index + 1, len(sentences)):
            shared = current & set(text_words(sentences[other_index]))
            if shared:
                connections.append(f"Satz {index + 1} und Satz {other_index + 1}: {', '.join(sorted(shared))}")
    return "Zusammenhänge: " + "; ".join(connections) if connections else "Keine gemeinsamen Schlüsselwörter gefunden."


def text_command(prompt):
    cleaned = prompt.strip()
    lower = cleaned.lower()
    # Special command for GAN-generated images (no argument required)
    if lower.startswith('/ganbild'):
        # Optional argument ignored
        return f"GAN-Bild: {get_random_gan_image() or 'Keine Bilder gefunden.'}"

    if lower in {"/hilfe", "/help", "/befehle"}:
        return (
            "Verfügbare Befehle:\n"
            "• /analyse <text>       - Textanalyse (Sprache, Wörter, Sätze, Lesezeit)\n"
            "• /zusammenfassung <t>  - Wichtigste Sätze zusammenfassen\n"
            "• /sprache <text>       - Sprache erkennen (Deutsch, Englisch, Französisch)\n"
            "• /sprich <text>        - Text lautvorlesen (offline, Windows SAPI, asynchron)\n"
            "• /zusammenhang <text>  - Gemeinsame Wörter zwischen Sätzen finden\n"
            "• /generiere <text>     - Text mit dem lokalen neuronalen RNN fortsetzen\n"
            "• /sprachtransformer <t> - Text mit dem selbstgebauten Transformer fortsetzen\n"
            "• /wissen                 - Bestätigte Lerninhalte anzeigen\n"
            "• /wissen-korrigieren <frage> | <antwort> - Lerninhalt ersetzen\n"
            "• /wissen-loeschen <suchtext> - Lerninhalt lokal löschen\n"
            "• /bild <beschreibung> - Thematische SVG-Vektorgrafik lokal erstellen\n"
            "• /modell [status|liste|auto <aufgabe>|setzen <groesse|rolle>|zuruecksetzen|laden <pfad>] - Lokale Modellverwaltung\n"
            "• /regel [liste|hinzufuegen <text>|entfernen <id>] - Dynamische Lernregeln\n"
            "• /bewertung [gut|schlecht|status] - Feedback und Fehleranalyse\n"
            "• /lernen [status|analyse|pruefen|beispiel Fehler => Korrektur|freigeben <id>|ablehnen <id> [grund]|export|export-pruefen] - Kontrollierter Lernzyklus\n"
            "• /pc <befehl>          - PC-Steuerung (hilfe, starte, suche, web, explorer, systeminfo)\n"
            "• /speichern <name>     - Aktuelle Unterhaltung als JSON speichern\n"
            "• /laden <name>         - Unterhaltung aus JSON laden\n"
            "• /gespeichert          - Gespeicherte Unterhaltungen anzeigen"
        )
    if lower == "/wissen":
        return list_learned_entries()
    if lower.startswith("/wissen-korrigieren "):
        argument = cleaned[len("/wissen-korrigieren "):].strip()
        if "|" not in argument:
            return "Verwendung: /wissen-korrigieren Frage | neue Antwort"
        question, answer = (part.strip() for part in argument.split("|", 1))
        return "Lerninhalt korrigiert." if save_confirmed_learning(question, answer) else "Frage und Antwort dürfen nicht leer sein."
    if lower.startswith("/wissen-loeschen "):
        return delete_learned_entry(cleaned[len("/wissen-loeschen "):])
    commands = {
        "/analyse": lambda text: "Analyse: " + analyze_text(text),
        "/sprich": lambda text: "Sprachausgabe ist asynchron aktiv (Windows SAPI).",
        "/zusammenfassung": summarize_text,
        "/sprache": lambda text: f"Erkannte Sprache: {detect_language(text)}",
        "/zusammenhang": find_connections,
        "/generiere": lambda text: "RNN-Fortsetzung: " + generate_text(text),
        "/schreibe": lambda text: "RNN-Fortsetzung: " + generate_text(text),
        "/fortsetzen": lambda text: "RNN-Fortsetzung: " + generate_text(text),
        "/sprachtransformer": lambda text: "Transformer-Fortsetzung: " + sprach_generate(text),
        "/ganbild": lambda _: f"GAN-Bild: {get_random_gan_image() or 'Keine Bilder gefunden.'}",
        "/besser übernehmen": lambda arg: selbst_impro.vorschlag_anwenden(arg.strip()),
        "/besser ablehnen": lambda arg: selbst_impro.vorschlag_verwerfen(arg.strip()),
    }
    for prefix, handler in commands.items():
        if lower.startswith(prefix):
            arg = cleaned[len(prefix):].lstrip(": ").strip()
            return handler(arg) if arg else f"Bitte gib nach {prefix} einen Text an."
# /vorschlag doesn't need a text argument - handled specially
    if lower == "/vorschlag":
        return selbst_impro.generiere_vorschlaege() or "Keine Vorschlaege verfuegbar."
    return None


def conversational_response(prompt, messages):
    lower_prompt = prompt.lower().strip()
    if lower_prompt in {"hallo", "hi", "hey", "guten morgen", "guten tag", "moin", "servus", "grüß gott"}:
        return "Hallo! Wie kann ich dir helfen?"
    if lower_prompt in {"danke", "danke dir", "vielen dank", "dankeschön"}:
        return "Gern geschehen!"
    if lower_prompt in {"tschüss", "tschuess", "bis später", "bis spaeter", "ciao", "auf wiedersehen"}:
        return "Bis später!"
    if lower_prompt.rstrip("?!.,") in {"wer bist du", "was bist du", "wie heißt du", "wie heisst du"}:
        return "Ich bin TET, eine kleine eigene Offline-KI. Ich arbeite vollständig auf deinem PC – ohne Cloud und ohne fertige Datenbank."
    if lower_prompt in {"wie geht es dir", "wie gehts", "wie geht's", "wie geht es dir?", "wie gehts?", "wie geht's?"}:
        return "Mir geht es gut! Ich laufe direkt lokal auf deinem System und bin einsatzbereit."

    follow_up_triggers = {"mehr", "warum", "wieso", "weshalb", "beispiel", "beispiele", "details", "genauer", "weiter", "erzähl mehr"}
    prompt_words = set(re.findall(r"[a-zA-ZäöüÄÖÜß0-9]+", lower_prompt))
    non_followup = prompt_words - follow_up_triggers - {"bitte", "noch", "dazu", "mir", "ein", "eine", "gib", "hast", "du", "mal"}
    if (prompt_words & follow_up_triggers) and len(non_followup) == 0:
        previous_answer = next(
            (
                str(message.get("text", "")).strip()
                for message in reversed(messages)
                if message.get("rolle", "").casefold() == "ki" and message.get("text")
            ),
            "",
        )
        if previous_answer:
            return f"Im bisherigen Verlauf: {previous_answer}"
    return None


def conversation_path(name):
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_")
    if not safe_name:
        return None
    return CONVERSATIONS_DIR / f"{safe_name}.json"


def save_conversation(name, messages):
    path = conversation_path(name)
    if path is None:
        return "Bitte gib einen Namen für die Unterhaltung an."
    CONVERSATIONS_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(messages, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"Unterhaltung gespeichert: {path.stem}"


def list_conversations():
    if not CONVERSATIONS_DIR.exists():
        return "Noch keine gespeicherten Unterhaltungen."
    names = sorted(path.stem for path in CONVERSATIONS_DIR.glob("*.json"))
    return "Gespeichert: " + ", ".join(names) if names else "Noch keine gespeicherten Unterhaltungen."


def load_conversation(name):
    path = conversation_path(name)
    if path is None or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def learn_dialogue(user_text, assistant_text):
    with DIALOGUE_FILE.open("a", encoding="utf-8") as dialogue:
        dialogue.write(f"\nBenutzer: {user_text}\nKI: {assistant_text}\n")


def save_confirmed_learning(question, answer):
    question = re.sub(r"\s+", " ", question).strip()
    answer = re.sub(r"\s+", " ", answer).strip()
    if not question or not answer:
        return False

    existing = LEARNED_FILE.read_text(encoding="utf-8") if LEARNED_FILE.exists() else ""
    blocks = re.split(r"(?=^---\s*(?:GELERNT|GEPRÜFT)[^\n]*---\s*$)", existing, flags=re.MULTILINE)
    question_key = question.casefold()
    kept_blocks = []
    for block in blocks:
        match = re.search(r"^Frage:\s*(.*?)\s*$", block, re.MULTILINE)
        if match and re.sub(r"\s+", " ", match.group(1)).strip().casefold() == question_key:
            continue
        if block.strip():
            kept_blocks.append(block.strip())

    timestamp = time.strftime("%Y-%m-%d %H:%M")
    new_block = (
        f"--- GEPRÜFT {timestamp}: {question} ---\n"
        f"Frage: {question}\n"
        f"Antwort: {answer}\n"
        "Quelle: Nach ausdrücklicher Bestätigung des Benutzers lokal gespeichert."
    )
    LEARNED_FILE.write_text("\n\n".join(kept_blocks + [new_block]) + "\n", encoding="utf-8")
    try:
        from tools.vektor_gedaechtnis import invalidate_vektor_gedaechtnis
        invalidate_vektor_gedaechtnis()
    except Exception:
        pass
    return True


def list_learned_entries():
    if not LEARNED_FILE.exists():
        return "Keine bestätigten Lerninhalte gespeichert."
    content = LEARNED_FILE.read_text(encoding="utf-8")
    entries = _parse_learned_entries(content)
    if not entries:
        return "Keine bestätigten Lerninhalte gespeichert."
    return "Bestätigte Lerninhalte:\n" + "\n".join(
        f"- {entry['title']}" for entry in entries
    )


def delete_learned_entry(search_text):
    search_text = re.sub(r"\s+", " ", search_text).strip().casefold()
    if not search_text:
        return "Bitte gib einen Suchtext an."
    if not LEARNED_FILE.exists():
        return "Keine bestätigten Lerninhalte gespeichert."
    content = LEARNED_FILE.read_text(encoding="utf-8")
    entries = _parse_learned_entries(content)
    kept = [entry for entry in entries if search_text not in entry["title"].casefold()]
    if len(kept) == len(entries):
        return "Kein passender Lerninhalt gefunden."
    blocks = [f"--- GELERNT: {entry['title']} ---\n{entry['body']}" for entry in kept]
    LEARNED_FILE.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")
    try:
        from tools.vektor_gedaechtnis import invalidate_vektor_gedaechtnis
        invalidate_vektor_gedaechtnis()
    except Exception:
        pass
    removed = len(entries) - len(kept)
    return f"{removed} Lerninhalt(e) gelöscht."


def chat(model):
    print("Offline-Chat gestartet. 'ende' beendet das Programm.")
    messages = []
    while True:
        try:
            prompt = input("Du > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if prompt.lower() in {"ende", "exit", "quit"}:
            break
        if not prompt:
            continue
        lower_prompt = prompt.lower()
        image_prompt = next((prompt[len(prefix):].strip() for prefix in IMAGE_COMMAND_PREFIXES if lower_prompt.startswith(prefix)), None)
        if image_prompt:
            try:
                response = create_image(image_prompt)
                print("KI > " + response)
                messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": response}))
            except OSError as error:
                print(f"KI > Bild konnte nicht gespeichert werden: {error}")
            continue
        text_response = text_command(prompt)
        if text_response:
            print("KI > " + text_response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": text_response}))
            continue
        if lower_prompt == "/speichern" or lower_prompt.startswith("/speichern "):
            name = prompt[len("/speichern"):].strip()
            print("KI > " + save_conversation(name, messages))
            continue
        if lower_prompt in {"/gespeichert", "/unterhaltungen"}:
            print("KI > " + list_conversations())
            continue
        if lower_prompt.startswith("/laden "):
            name = prompt[len("/laden "):].strip()
            loaded = load_conversation(name)
            if loaded is None:
                print("KI > Diese Unterhaltung wurde nicht gefunden.")
            else:
                messages = loaded
                print(f"KI > Unterhaltung geladen: {name} ({len(messages)} Nachrichten)")
            continue
        print("KI > Ich denke kurz nach ...")
        time.sleep(0.25)
        if lower_prompt.startswith("/pc"):
            try:
                response = execute_pc_command(prompt, confirm=confirm_pc_action)
            except (OSError, UnicodeDecodeError) as error:
                response = f"PC-Fehler > {error}"
            print("PC > " + response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "pc", "text": response}))
            continue
        natural_pc_command = normalize_natural_command(prompt)
        if natural_pc_command:
            try:
                response = execute_pc_command(natural_pc_command, confirm=confirm_pc_action)
            except (OSError, UnicodeDecodeError) as error:
                response = f"PC-Fehler > {error}"
            print("PC > " + response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "pc", "text": response}))
            continue
        if not hasattr(model, "index") and hasattr(model, "generate"):
            response = model.generate(prompt, max_new_tokens=120, temperature=0.8, top_p=0.9)
            print("KI > " + response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": response}))
            continue
        detected_intent = classify_intent(prompt)
        if detected_intent == "smalltalk":
            response = smalltalk_response(prompt) or "Alles klar."
            print("KI > " + response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": response}))
            continue
        search_prefixes = ("suche ", "such nach ", "google ", "öffne suche ", "oeffne suche ")
        search_query = next((prompt[len(prefix):].strip() for prefix in search_prefixes if lower_prompt.startswith(prefix)), None)
        if search_query:
            try:
                response = execute_pc_command(f"/pc suche {search_query}", confirm=confirm_pc_action)
            except (OSError, UnicodeDecodeError) as error:
                response = f"PC-Fehler > {error}"
            print("PC > " + response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "pc", "text": response}))
            continue
        site_name = lower_prompt.removeprefix("öffne ").removeprefix("oeffne ").removeprefix("starte ").strip()
        if known_site_url(site_name):
            try:
                response = execute_pc_command(f"/pc web {site_name}", confirm=confirm_pc_action)
            except (OSError, UnicodeDecodeError) as error:
                response = f"PC-Fehler > {error}"
            print("PC > " + response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "pc", "text": response}))
            continue
        conversational = conversational_response(prompt, messages)
        if conversational:
            response = format_response(conversational)
            print("KI > " + response)
            learn_dialogue(prompt, response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": response}))
            continue
        if hasattr(model, "index"):
            known_prompt = "".join(character for character in prompt if character in model.index)
        else:
            known_prompt = prompt
        if not known_prompt:
            print("KI > Dieser Text enthält noch keine gelernten Zeichen.")
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": "Unbekannter Text."}))
            continue
        source, local_answer = route_prompt(prompt)
        if local_answer:
            response = format_response(local_answer)
            print("KI > " + response)
            learn_dialogue(prompt, response)
            messages.extend(({"rolle": "du", "text": prompt}, {"rolle": "ki", "text": response}))
            continue
        print("KI > Dazu habe ich noch kein geprüftes Wissen.")
        messages.append({"rolle": "du", "text": prompt})
        try:
            choice = input("KI > Soll ich das Thema mit zwei Quellen prüfen und lernen? (ja/nein) ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if choice in {"ja", "j", "yes", "y"}:
            try:
                response = execute_pc_command(f"/pc suche {prompt}", confirm=confirm_pc_action)
            except (OSError, UnicodeDecodeError) as error:
                response = f"PC-Fehler > {error}"
            print("PC > " + response)
            save_confirmed_learning(prompt, response)
            learn_dialogue(prompt, response)
            messages.extend(({"rolle": "du", "text": choice}, {"rolle": "pc", "text": response}))
        else:
            response = "In Ordnung. Ich lerne dieses Thema erst nach deiner Zustimmung."
            print("KI > " + response)
            learn_dialogue(prompt, response)
            messages.extend(({"rolle": "du", "text": choice}, {"rolle": "ki", "text": response}))


def main():
    command = sys.argv[1].lower() if len(sys.argv) > 1 else "chat"
    if command == "train":
        build_model(include_dialogue="--mit-dialogen" in sys.argv[2:])
    elif command == "train-code":
        include_dialogue = "--mit-dialogen" in sys.argv[3:]
        arguments = [argument for argument in sys.argv[3:] if argument != "--mit-dialogen"]
        if len(arguments) > 2:
            print("Verwendung: python ki.py train-code <ordner> [epochen] [max_fehler] [--mit-dialogen]")
            return
        try:
            epochs = int(arguments[0]) if len(arguments) >= 1 else 50
            target_errors = int(arguments[1]) if len(arguments) == 2 else 100
            if epochs < 1 or target_errors < 0:
                raise ValueError
        except ValueError:
            print("Die Epochenzahl muss eine positive ganze Zahl sein.")
            return
        build_model(sys.argv[2], epochs, target_errors, include_dialogue=include_dialogue)
    elif command in {"train-dauerhaft", "continuous-train"}:
        include_dialogue = "--mit-dialogen" in sys.argv[3:]
        arguments = [argument for argument in sys.argv[3:] if argument != "--mit-dialogen"]
        if len(arguments) > 3:
            print("Verwendung: python ki.py train-dauerhaft <ordner> [epochen] [max_fehler] [pause_sekunden] [--mit-dialogen]")
            return
        try:
            epochs = int(arguments[0]) if len(arguments) >= 1 else 1
            target_errors = int(arguments[1]) if len(arguments) >= 2 else 0
            pause_seconds = float(arguments[2]) if len(arguments) == 3 else 5.0
            if epochs < 1 or target_errors < 0 or pause_seconds < 0:
                raise ValueError
        except ValueError:
            print("Epochen und Pause müssen gültig sein; Epochen mindestens 1, Pause mindestens 0.")
            return
        continuous_train(sys.argv[2], epochs, target_errors, pause_seconds, include_dialogue)
    elif command in {"generate", "generiere"}:
        prompt = sys.argv[2] if len(sys.argv) > 2 else "Die KI"
        length = int(sys.argv[3]) if len(sys.argv) > 3 else 120
        temperature = float(sys.argv[4]) if len(sys.argv) > 4 else 0.7
        print(generate_text(prompt, length=length, temperature=temperature))
    elif command == "chat":
        model = load_primary_model(fallback_to_legacy=True)
        if model is None:
            print("Noch kein Modell vorhanden. Starte zuerst: python ki.py train oder python train_torch.py --size medium")
            return
        tet_listener = start_tet_listener()
        try:
            chat(model)
        finally:
            if tet_listener is not None:
                tet_listener.stop()
    elif command == "engine-synth":
        count = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        if count < 1:
            print("Die Anzahl muss mindestens 1 sein.")
            return
        arithmetic_inputs, arithmetic_targets = SyntheticData.arithmetic(count)
        DATA_STORAGE.mkdir(parents=True, exist_ok=True)
        synthetic_path = DATA_STORAGE / "synthetische_daten.json"
        synthetic_path.write_text(json.dumps({
            "arithmetic": {"inputs": arithmetic_inputs, "targets": arithmetic_targets},
            "logic": SyntheticData.logic_puzzles(count),
            "grammar": SyntheticData.grammar(count),
        }, ensure_ascii=True), encoding="utf-8")
        print(f"Arithmetik: {len(arithmetic_inputs)} Beispiele")
        print(f"Logik: {len(SyntheticData.logic_puzzles(count))} Beispiele")
        print(f"Grammatik: {len(SyntheticData.grammar(count))} Beispiele")
        print(f"Erstes Ziel: {arithmetic_targets[0][0]:.3f}")
        print(f"Gespeichert: {synthetic_path}")
    elif command == "engine-rl":
        episodes = int(sys.argv[2]) if len(sys.argv) > 2 else 100
        if episodes < 1:
            print("Die Episodenanzahl muss mindestens 1 sein.")
            return
        agent = QAgent(seed=SEED)
        rewards = agent.train(GridWorld(), episodes=episodes)
        print(f"RL abgeschlossen: {episodes} Episoden, Q-Werte: {len(agent.values)}, letzte Belohnung: {rewards[-1]:.3f}")
    elif command == "engine-web":
        if len(sys.argv) != 3:
            print("Verwendung: python ki.py engine-web <url>")
            return
        text = LiveInput.fetch_web_text(sys.argv[2])
        print(text[:2000])
    elif command == "engine-train":
        epochs = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        checkpoint = sys.argv[3] if len(sys.argv) > 3 else str(MODEL_STORAGE / "engine_checkpoint.json")
        if epochs < 1:
            print("Die Epochenanzahl muss mindestens 1 sein.")
            return
        inputs, targets = SyntheticData.arithmetic(100)
        model = Sequential(Linear(2, 8, seed=SEED), Activation("relu"), Linear(8, 1, seed=SEED + 1))
        curriculum = Curriculum(["leicht", "mittel", "schwer"])
        curriculum_data = [
            SyntheticData.arithmetic(25, seed=SEED),
            SyntheticData.arithmetic(50, seed=SEED + 1),
            SyntheticData.arithmetic(100, seed=SEED + 2),
        ]
        pipeline = TrainingPipeline(model, checkpoint, curriculum, curriculum_data)
        resumed = pipeline.load()
        losses = pipeline.train(inputs, targets, epochs)
        status = "fortgesetzt" if resumed else "neu gestartet"
        print(f"Engine-Training {status}: Epoche {pipeline.epoch}, Verlust: {losses[-1]:.6f}, Stufe: {curriculum.current}")
    elif command == "sprach-train":
        if len(sys.argv) not in {2, 3, 4, 5, 6}:
            print("Verwendung: python ki.py sprach-train [checkpoint] [epochen] [block_groesse] [breite_neuronen]")
            return
        checkpoint = sys.argv[2] if len(sys.argv) > 2 else None
        try:
            epochs = int(sys.argv[3]) if len(sys.argv) > 3 else 20
            block_size = int(sys.argv[4]) if len(sys.argv) > 4 else 64
            width = int(sys.argv[5]) if len(sys.argv) > 5 else 64
            if epochs < 1 or block_size < 1 or width < 1:
                raise ValueError
        except ValueError:
            print("Epochen, Blockgröße und Breite müssen positive ganze Zahlen sein.")
            return
        build_sprach_model(epochs=epochs, width=width, block_size=block_size, checkpoint=checkpoint)
    elif command == "sprach-generiere":
        if len(sys.argv) < 3:
            print("Verwendung: python ki.py sprach-generiere <prompt> [checkpoint]")
            return
        prompt = sys.argv[2]
        checkpoint = sys.argv[3] if len(sys.argv) > 3 else None
        print(sprach_generate(prompt, length=120, checkpoint=checkpoint))
    elif command == "sprach-train-torch":
        # Neues PyTorch-Modell trainieren
        # Verwendung: python ki.py sprach-train-torch [size] [epochen] [batch_size]
        size = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in ("nano", "small", "medium", "large") else "small"
        try:
            epochs = int(sys.argv[3]) if len(sys.argv) > 3 else 20
            batch_size = int(sys.argv[4]) if len(sys.argv) > 4 else 4
            if epochs < 1 or batch_size < 1:
                raise ValueError
        except ValueError:
            print("Epochen und Batch-Größe müssen positive ganze Zahlen sein.")
            return
        build_torch_model(size=size, epochs=epochs, batch_size=batch_size)
    elif command == "torch-generiere":
        if len(sys.argv) < 3:
            print("Verwendung: python ki.py torch-generiere <prompt> [max_tokens] [temperatur]")
            return
        prompt = sys.argv[2]
        try:
            max_tokens = int(sys.argv[3]) if len(sys.argv) > 3 else 150
            temperature = float(sys.argv[4]) if len(sys.argv) > 4 else 0.8
        except ValueError:
            print("max_tokens muss eine ganze Zahl, Temperatur eine Dezimalzahl sein.")
            return
        print(torch_generate(prompt, max_new_tokens=max_tokens, temperature=temperature))
    else:
        print("Verwendung: python ki.py [train|train-code|train-dauerhaft|generate|chat|" +
              "sprach-train|sprach-generiere|" +
              "engine-synth|engine-rl|engine-web|engine-train]")
        print()
        print("  100% Unabhängig & Bibliotheksfrei (Reines Python):")
        print("    python ki.py train                         # Zeichen-RNN auf wissen.txt trainieren")
        print("    python ki.py generate 'Die KI'             # Text mit RNN fortsetzen")
        print("    python ki.py sprach-train [epochen] [block] [breite] # Transformer (BPE) trainieren")
        print("    python ki.py sprach-generiere 'Die KI'     # Text mit Transformer fortsetzen")
        print("    python ki.py chat                          # Interaktiver lokaler Offline-Chat")


if __name__ == "__main__":
    main()