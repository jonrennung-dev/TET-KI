"""TET Baseline Evaluation Suite

Misst Trefferquote, Antwortzeiten und Validierungsverlust der bestehenden TET-Engine
anhand von eval/fragen_de.json und speichert das Ergebnis in eval/baseline.json.
"""

from __future__ import annotations

import json
import math
import platform
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

# Projektwurzel in Pfad aufnehmen
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ki import (
    analyze_text,
    classify_intent,
    conversational_response,
    detect_language,
    find_connections,
    format_response,
    generate_text,
    learned_answer,
    list_conversations,
    load_conversation,
    save_conversation,
    smalltalk_response,
    sprach_generate,
    summarize_text,
    text_command,
)
from pc_steuerung import execute as execute_pc_command, normalize_natural_command
from ki_engine import SyntheticData, QAgent, GridWorld


def _safe_confirm(action: str, command: str) -> bool:
    """Bestätigungshilfe für Testläufe: Erlaubt nur Lese-/Status-/Trockenlauf-Befehle."""
    lower_cmd = command.lower()
    if any(k in lower_cmd for k in ["status", "systeminfo", "apps", "hilfe", "trockenlauf", "plan"]):
        return True
    return False


def simulate_tet_response(prompt: str) -> tuple[str, str]:
    """Simuliert den Routing- und Antwortpfad von TET im aktuellen Core-Dispatcher.

    Gibt (Antworttext, Sender/Kanal) zurück.
    """
    lower_prompt = prompt.lower().strip()

    # 1. Direkte Textbefehle (/analyse, /zusammenfassung, /sprache, /zusammenhang, /generiere, /hilfe)
    text_res = text_command(prompt)
    if text_res:
        return text_res, "KI"

    # 2. Transformer
    if lower_prompt.startswith(("/transformer", "/sprachtransformer")):
        prefix = "/sprachtransformer" if lower_prompt.startswith("/sprachtransformer") else "/transformer"
        sub_text = prompt[len(prefix):].lstrip(": ").strip()
        if not sub_text:
            return "Bitte gib einen Text für den Sprachtransformer an.", "Transformer"
        return sprach_generate(sub_text), "Transformer"

    # 3. Code-Befehle
    if lower_prompt.startswith("/code "):
        sub = prompt[len("/code "):].strip()
        if sub == "status":
            base = ROOT_DIR / "code_daten"
            exts = {".py", ".js", ".ts", ".cpp", ".cs", ".go", ".rs", ".html", ".css", ".sql", ".java"}
            count = sum(1 for p in base.rglob("*") if p.suffix.lower() in exts) if base.is_dir() else 0
            return f"Code-Datenbestand: {count} Quellcode-Dateien in {base}.", "KI"
        if sub.startswith("suche "):
            term = sub[len("suche "):].strip().lower()
            base = ROOT_DIR / "code_daten"
            treffer = []
            if base.is_dir():
                for p in base.rglob("*"):
                    if p.is_file() and term in p.name.lower():
                        treffer.append(p.name)
            return f"Code-Suche: {len(treffer)} gefundene Dateien für '{term}'.", "KI"
        return "Code-Befehl verarbeitet.", "KI"

    # 4. Engine-Befehle
    if lower_prompt.startswith(("/engine", "engine")):
        parts = prompt.split(maxsplit=2)
        action = parts[1].lower() if len(parts) > 1 else "hilfe"
        if action == "hilfe":
            return "/engine synth [anzahl] | /engine rl [episoden] | /engine train [epochen] | /engine web <url>", "Engine"
        return f"Engine-Befehl {action} erkannt.", "Engine"

    # 5. PC-Befehle
    if lower_prompt.startswith("/pc"):
        try:
            return execute_pc_command(prompt, confirm=_safe_confirm), "PC"
        except Exception as err:
            return f"PC-Fehler: {err}", "PC"

    # 6. Profil
    if lower_prompt == "/profil":
        try:
            from gedaechtnis import lade_profil
            profil = lade_profil()
            return f"Profil & Gedächtnis: {len(profil)} Fakten gespeichert.", "KI"
        except Exception as err:
            return f"Profil-Fehler: {err}", "KI"

    # 7. Speichern & Unterhaltungen
    if lower_prompt.startswith("/speichern"):
        name = prompt[len("/speichern"):].strip()
        return save_conversation(name, [{"rolle": "system", "text": "eval"}]), "System"
    if lower_prompt in {"/gespeichert", "/unterhaltungen"}:
        return list_conversations(), "System"

    # 8. Smalltalk
    if classify_intent(prompt) == "smalltalk":
        ans = smalltalk_response(prompt)
        return ans or "Alles klar.", "KI"

    # 9. Conversational Follow-up
    conv = conversational_response(prompt, [])
    if conv:
        return format_response(conv), "KI"

    # 10. Gelerntes Wissen / Vektor-Gedächtnis
    answer = learned_answer(prompt)
    if answer:
        return format_response(answer), "KI"

    return "Dazu habe ich momentan kein geprüftes Wissen in gelernt.txt oder wissen.txt.", "KI"


def _build_collected_fixture_memory(test_cases):
    """Baut ein isoliertes, rein lokales Vektor-Gedächtnis aus Eval-Fixtures."""
    from tools import vektor_gedaechtnis as vectors

    records = [
        {"quelle": case["fixture_quelle"], "text": case["fixture_text"]}
        for case in test_cases
        if case.get("kategorie") == "gesammelt_fixture"
    ]
    with tempfile.TemporaryDirectory(prefix="tet-eval-v2-") as temp_dir:
        fixture_path = Path(temp_dir) / "wissen_gesammelt.jsonl"
        fixture_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )
        path_overrides = {
            "WISSEN_DATEI": Path(temp_dir) / "kein_wissen.txt",
            "GELERNT_DATEI": Path(temp_dir) / "kein_gelernt.txt",
            "GEDAECHTNIS_DATEI": Path(temp_dir) / "kein_gedaechtnis.json",
            "GESAMMELT_DATEI": fixture_path,
        }
        originals = {name: getattr(vectors, name) for name in path_overrides}
        try:
            for name, value in path_overrides.items():
                setattr(vectors, name, value)
            memory = vectors.VektorGedaechtnis()
            memory.indizieren()
            return memory
        finally:
            for name, value in originals.items():
                setattr(vectors, name, value)


def simulate_tet_response_v2(item: dict, fixture_memory=None) -> tuple[str, str, str]:
    """Führt Eval-v2-Fälle offline durch und benennt den Antwortpfad."""
    prompt = item["frage"]
    category = item.get("kategorie", "")
    from core import tet_core
    from core.tet_core import handle_command

    if category == "gesammelt_fixture":
        if fixture_memory is None:
            return "Dazu habe ich momentan kein geprüftes Wissen in den lokalen Test-Fixtures.", "KI", "retrieval"

        with patch.object(tet_core, "learned_answer", side_effect=fixture_memory.beste_antwort):
            result = handle_command(
                prompt,
                context={"settings": {"auto_tools": False}},
                confirm_callback=_safe_confirm,
            )
    else:
        with tempfile.TemporaryDirectory(prefix="tet-eval-v2-output-") as temp_dir:
            with patch.object(tet_core, "DATA_STORAGE", Path(temp_dir)):
                result = handle_command(
                    prompt,
                    context={"settings": {"auto_tools": False}},
                    confirm_callback=_safe_confirm,
                )
    if result.tag == "transformer":
        route = "modellgenerierung"
    elif category.startswith(("wissen_", "unbeantwortbar")) or category == "gesammelt_fixture":
        route = "retrieval"
    elif category == "smalltalk":
        route = "smalltalk"
    else:
        route = "befehl"
    return result.text, result.sender, route


def compute_validation_loss(heldout_path: Path | None = None) -> dict:
    """Berechnet Cross-Entropy-Loss und Perplexity auf dem gewählten lokalen Text."""
    try:
        import torch
        from torch_transformer import TETTransformer
        from tokenizer import BPETokenizer

        evaluation_path = ROOT_DIR / "wissen.txt" if heldout_path is None else Path(heldout_path)
        if not evaluation_path.is_absolute():
            evaluation_path = ROOT_DIR / evaluation_path
        if not evaluation_path.is_file():
            return {"error": f"Evaluationsdatei nicht gefunden: {evaluation_path.name}"}

        lines = [line.strip() for line in evaluation_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not lines:
            return {"error": f"Evaluationsdatei ist leer: {evaluation_path.name}"}

        val_lines = lines if heldout_path is not None else [line for idx, line in enumerate(lines) if idx % 5 == 0]
        val_text = "\n".join(val_lines)

        model_path = ROOT_DIR / "engine_modelle" / "tet_medium.pt"
        if not model_path.is_file():
            model_path = ROOT_DIR / "engine_modelle" / "tet_small.pt"
        if not model_path.is_file():
            model_path = ROOT_DIR / "engine_modelle" / "tet_nano.pt"

        if not model_path.is_file():
            return {"error": "Kein PyTorch-Modell unter engine_modelle gefunden"}

        device = torch.device("cpu")
        wrapper = TETTransformer.load(model_path, device=device)
        wrapper.model.eval()

        token_ids = wrapper.tokenizer.encode(val_text)
        if len(token_ids) < 32:
            return {"error": "Zu wenige Validierungs-Tokens"}

        # In Chunks von context_len (z.B. 256) aufteilen
        chunk_size = min(256, getattr(wrapper, "context_len", 256))
        losses = []
        total_eval_tokens = 0

        with torch.no_grad():
            for i in range(0, len(token_ids) - chunk_size, chunk_size):
                chunk = token_ids[i : i + chunk_size]
                chunk_tensor = torch.tensor([chunk], dtype=torch.long, device=device)
                loss = wrapper.model.compute_loss(chunk_tensor)
                losses.append(loss.item())
                total_eval_tokens += len(chunk)

        if not losses:
            # Falls kürzer als 256 Tokens
            chunk_tensor = torch.tensor([token_ids[:min(len(token_ids), chunk_size)]], dtype=torch.long, device=device)
            with torch.no_grad():
                loss = wrapper.model.compute_loss(chunk_tensor)
                losses.append(loss.item())
            total_eval_tokens = len(token_ids)

        avg_loss = float(statistics.mean(losses))
        ppl = float(math.exp(min(avg_loss, 20.0)))

        return {
            "modell_datei": model_path.name,
            "evaluationsdatei": evaluation_path.name,
            "parameter_anzahl": sum(p.numel() for p in wrapper.model.parameters()),
            "validierungs_verlust": round(avg_loss, 4),
            "perplexity": round(ppl, 2),
            "evaluierte_tokens": total_eval_tokens,
        }
    except Exception as exc:
        return {"error": str(exc)}


def _result_output_path(v2: bool, as_baseline: bool, baseline_name: str | None) -> Path:
    eval_dir = ROOT_DIR / "eval"
    if not as_baseline:
        if baseline_name is not None:
            raise ValueError("--baseline-name erfordert --als-baseline.")
        version = "v2" if v2 else "v1"
        timestamp = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        return eval_dir / "laeufe" / f"{timestamp}_{version}.json"

    name = baseline_name or ("baseline_v2.json" if v2 else "baseline.json")
    if Path(name).name != name or not re.fullmatch(r"baseline[^/\\]*\.json", name):
        raise ValueError("Der Baseline-Dateiname muss ein einzelner baseline*.json-Dateiname sein.")
    target = eval_dir / name
    if target.exists():
        raise FileExistsError(f"Baseline existiert bereits und wird nicht überschrieben: {target}")
    return target


def run_benchmark(
    v2: bool = False,
    as_baseline: bool = False,
    baseline_name: str | None = None,
    fragen_datei: str | None = None,
) -> dict:
    """Führt den gesamten Evaluationsdurchlauf aus."""
    if fragen_datei is not None and (
        not v2 or Path(fragen_datei).name != fragen_datei or Path(fragen_datei).suffix != ".json"
    ):
        raise ValueError("--fragen-datei benötigt --v2 und einen JSON-Dateinamen aus eval/.")
    fragen_name = fragen_datei or ("fragen_de_v2.json" if v2 else "fragen_de.json")
    fragen_path = ROOT_DIR / "eval" / fragen_name
    if not fragen_path.is_file():
        raise FileNotFoundError(f"{fragen_path} nicht gefunden")
    out_path = _result_output_path(v2, as_baseline, baseline_name)

    testfaelle = json.loads(fragen_path.read_text(encoding="utf-8"))
    ergebnisse = []
    antwortzeiten = []
    kategorien_stats = {
        item.get("kategorie", "wissen"): {"gesamt": 0, "treffer": 0, "zeiten": [], "quellen_noetig": 0, "quellen_vorhanden": 0}
        for item in testfaelle
    }
    route_stats: dict[str, dict[str, int]] = {}
    fixture_memory = _build_collected_fixture_memory(testfaelle) if v2 else None

    print(f"Starte TET Baseline Evaluation ({len(testfaelle)} Testfälle)...")
    t0_all = time.perf_counter()

    for item in testfaelle:
        item_id = item["id"]
        kategorie = item.get("kategorie", "wissen")
        frage = item["frage"]
        erwartete = [s.lower() for s in item.get("erwartete_stichwoerter", [])]
        min_treffer = max(1, min(2, len(erwartete)))

        t0 = time.perf_counter()
        try:
            if v2:
                antwort, kanal, route = simulate_tet_response_v2(item, fixture_memory)
            else:
                antwort, kanal = simulate_tet_response(frage)
                route = "legacy"
            fehler = None
        except Exception as e:
            antwort = ""
            kanal = "Fehler"
            route = "fehler"
            fehler = str(e)
        duration_ms = (time.perf_counter() - t0) * 1000.0

        antwortzeiten.append(duration_ms)
        ant_lower = antwort.lower()

        gefundene_stichwoerter = [s for s in erwartete if s in ant_lower]
        ist_treffer = (len(gefundene_stichwoerter) >= min_treffer) and (fehler is None)
        quelle_noetig = bool(item.get("quelle_noetig", False))
        quelle_vorhanden = bool(re.search(r"\[Quelle:\s*[^\]]+\]", antwort, re.IGNORECASE))

        kategorien_stats[kategorie]["gesamt"] += 1
        if ist_treffer:
            kategorien_stats[kategorie]["treffer"] += 1
        kategorien_stats[kategorie]["zeiten"].append(duration_ms)
        if quelle_noetig:
            kategorien_stats[kategorie]["quellen_noetig"] += 1
            if quelle_vorhanden:
                kategorien_stats[kategorie]["quellen_vorhanden"] += 1
        if v2:
            route_stats.setdefault(route, {"gesamt": 0, "treffer": 0})
            route_stats[route]["gesamt"] += 1
            if ist_treffer:
                route_stats[route]["treffer"] += 1

        einzel_ergebnis = {
            "id": item_id,
            "kategorie": kategorie,
            "frage": frage,
            "antwort": antwort[:200] + ("..." if len(antwort) > 200 else ""),
            "kanal": kanal,
            "dauer_ms": round(duration_ms, 2),
            "treffer": ist_treffer,
            "gefundene_stichwoerter": gefundene_stichwoerter,
            "erwartete_stichwoerter": erwartete,
            "fehler": fehler,
        }
        if v2:
            einzel_ergebnis.update({
                "antwortpfad": route,
                "quelle_noetig": quelle_noetig,
                "quelle_vorhanden": quelle_vorhanden,
            })
        ergebnisse.append(einzel_ergebnis)

    total_duration_s = time.perf_counter() - t0_all
    gesamt_treffer = sum(1 for e in ergebnisse if e["treffer"])
    gesamt_quote = (gesamt_treffer / len(ergebnisse)) * 100.0

    print("Berechne Validierungsverlust...")
    heldout_path = ROOT_DIR / "eval" / "heldout_v2.txt" if v2 else None
    val_metrics = compute_validation_loss(heldout_path=heldout_path)

    # Statistische Auswertung Zeiten
    antwortzeiten_sorted = sorted(antwortzeiten)
    p95_idx = int(0.95 * len(antwortzeiten_sorted))

    category_results = {
        category: {
            "gesamt": stats["gesamt"],
            "treffer": stats["treffer"],
            "durchschnitt_ms": round(statistics.mean(stats["zeiten"]) if stats["zeiten"] else 0.0, 2),
            "quellen_noetig": stats["quellen_noetig"],
            "quellen_vorhanden": stats["quellen_vorhanden"],
        }
        for category, stats in kategorien_stats.items()
    }
    if not v2:
        for category, stats in kategorien_stats.items():
            category_results[category]["trefferquote_prozent"] = round(
                (stats["treffer"] / stats["gesamt"] * 100.0) if stats["gesamt"] else 0.0,
                2,
            )

    metrics = {
        "testfaelle_gesamt": len(ergebnisse),
        "treffer_gesamt": gesamt_treffer,
        "trefferquote_prozent": round(gesamt_quote, 2),
        "gesamtdauer_sekunden": round(total_duration_s, 2),
        "kategorien": category_results,
        "antwortzeit_ms": {
            "durchschnitt": round(statistics.mean(antwortzeiten), 2),
            "median": round(statistics.median(antwortzeiten), 2),
            "min": round(min(antwortzeiten), 2),
            "max": round(max(antwortzeiten), 2),
            "p95": round(antwortzeiten_sorted[p95_idx], 2),
        },
        "validierungs_verlust": val_metrics,
    }
    if v2:
        metrics["antwortpfade"] = route_stats
        metrics["erfolgskriterien_fallzahlen"] = {
            "wissen_woertlich": {"mindestens": 20, "von": 25},
            "wissen_umformuliert": {"mindestens": 15, "von": 25},
            "gesammelt_fixture": {"mindestens": 25, "von": 25},
            "unbeantwortbar": {"mindestens": 25, "von": 25},
            "smalltalk": {"mindestens": 25, "von": 25},
            "befehl": {"mindestens": 23, "von": 25},
        }

    summary = {
        "zeitstempel": time.strftime("%Y-%m-%d %H:%M:%S"),
        "eval_version": 2 if v2 else 1,
        "plattform": {
            "system": platform.system(),
            "release": platform.release(),
            "prozessor": platform.processor(),
            "python_version": platform.python_version(),
        },
        "metriken": metrics,
        "einzel_ergebnisse": ergebnisse,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8") as output_file:
        json.dump(summary, output_file, ensure_ascii=False, indent=2)
    print(f"\nEval-Ergebnis gespeichert in {out_path}")
    print(f"Gesamt-Trefferquote: {summary['metriken']['trefferquote_prozent']}% ({gesamt_treffer}/{len(ergebnisse)})")
    print(f"Antwortzeit Ø: {summary['metriken']['antwortzeit_ms']['durchschnitt']} ms | Median: {summary['metriken']['antwortzeit_ms']['median']} ms")
    if "validierungs_verlust" in val_metrics:
        print(f"Validierungsverlust: {val_metrics['validierungs_verlust']} (Perplexity: {val_metrics['perplexity']}) mit {val_metrics['modell_datei']}")
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Führt TET-Evaluation lokal aus.")
    parser.add_argument("--v2", action="store_true", help="Eval v2 ausführen")
    parser.add_argument("--fragen-datei", help="Alternative v2-Fragendatei innerhalb von eval/")
    parser.add_argument("--als-baseline", action="store_true", help="Ergebnis als neue, noch nicht vorhandene Baseline speichern")
    parser.add_argument("--baseline-name", help="Neuer Zielname, z. B. baseline_v2b.json (nur mit --als-baseline)")
    arguments = parser.parse_args()
    run_benchmark(
        v2=arguments.v2,
        as_baseline=arguments.als_baseline,
        baseline_name=arguments.baseline_name,
        fragen_datei=arguments.fragen_datei,
    )
