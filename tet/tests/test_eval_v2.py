"""Tests für Eval v2, vollständig lokal und ohne echte Netzwerkanfragen."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import tet_core
from eval import run_eval
from tokenizer import BPETokenizer


class EvalV2Tests(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads((run_eval.ROOT_DIR / "eval" / "fragen_de_v2.json").read_text(encoding="utf-8"))

    def test_suite_has_150_cases_in_six_balanced_categories(self):
        categories = {}
        identifiers = set()
        questions = set()
        for case in self.cases:
            identifiers.add(case["id"])
            questions.add(case["frage"])
            categories[case["kategorie"]] = categories.get(case["kategorie"], 0) + 1
            self.assertIn("erwartete_stichwoerter", case)
            self.assertIn("quelle_noetig", case)
            expected_minimum = 2 if len(case["erwartete_stichwoerter"]) >= 2 else 1
            self.assertEqual(case["min_treffer"], expected_minimum, case["id"])
        self.assertEqual(len(identifiers), 150)
        self.assertEqual(len(questions), 150)
        self.assertEqual(len(categories), 6)
        self.assertEqual(set(categories.values()), {25})
        by_id = {case["id"]: case for case in self.cases}
        self.assertTrue(by_id["B017"]["erwartete_stichwoerter"])
        self.assertTrue(by_id["B018"]["erwartete_stichwoerter"])

    def test_collected_fixture_uses_local_vector_retrieval_and_source(self):
        case = next(item for item in self.cases if item["id"] == "G001")
        memory = run_eval._build_collected_fixture_memory([case])
        with patch.object(tet_core, "handle_command", wraps=tet_core.handle_command) as handle:
            answer, sender, route = run_eval.simulate_tet_response_v2(case, memory)
        self.assertIn("Kobaltdaten", answer)
        # M4a: Der Quellen-Tag kommt jetzt aus dem Retrieval-Pfad selbst (tet_core), nicht aus dem Eval.
        self.assertIn("[Quelle: fixture://tet/neralith]", answer)
        self.assertEqual(sender, "KI")
        self.assertEqual(route, "retrieval")
        handle.assert_called_once()

    def test_safe_command_path_never_uses_network(self):
        case = next(item for item in self.cases if item["id"] == "B001")
        with patch("urllib.request.urlopen", side_effect=AssertionError("network access")), \
             patch("urllib.request.build_opener", side_effect=AssertionError("network access")):
            answer, _, route = run_eval.simulate_tet_response_v2(case)
        self.assertIn("/analyse", answer)
        self.assertEqual(route, "befehl")

    def test_synthetic_command_does_not_touch_project_data(self):
        case = next(item for item in self.cases if item["id"] == "B025")
        generated_file = Path("engine_daten/synthetische_daten_gui.json")
        previous_contents = generated_file.read_bytes() if generated_file.is_file() else None
        with patch("urllib.request.urlopen", side_effect=AssertionError("network access")), \
             patch("urllib.request.build_opener", side_effect=AssertionError("network access")):
            answer, _, _ = run_eval.simulate_tet_response_v2(case)
        self.assertIn("gespeichert", answer)
        current_contents = generated_file.read_bytes() if generated_file.is_file() else None
        self.assertEqual(current_contents, previous_contents)

    def test_heldout_text_is_large_enough_for_perplexity(self):
        heldout = run_eval.ROOT_DIR / "eval" / "heldout_v2.txt"
        token_count = len(BPETokenizer.load().encode(heldout.read_text(encoding="utf-8")))
        self.assertGreaterEqual(token_count, 32)

    def test_v2_default_writes_timestamped_run_and_preserves_baselines(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            eval_dir = root / "eval"
            eval_dir.mkdir()
            cases_path = eval_dir / "fragen_de_v2.json"
            cases_path.write_text(json.dumps([{
                "id": "S001",
                "kategorie": "smalltalk",
                "frage": "Hallo",
                "erwartete_stichwoerter": ["hallo"],
                "min_treffer": 1,
                "quelle_noetig": False,
            }]), encoding="utf-8")
            baseline_v1 = eval_dir / "baseline.json"
            baseline_v1.write_text("unverändert", encoding="utf-8")
            baseline_v2 = eval_dir / "baseline_v2.json"
            baseline_v2.write_text("bestehende v2", encoding="utf-8")
            with patch.object(run_eval, "ROOT_DIR", root), \
                 patch.object(run_eval, "compute_validation_loss", return_value={"fixture": True}), \
                 patch.object(run_eval, "simulate_tet_response_v2", return_value=("Hallo!", "KI", "smalltalk")):
                summary = run_eval.run_benchmark(v2=True)
                repeated_summary = run_eval.run_benchmark(v2=True)
            self.assertEqual(summary["eval_version"], 2)
            self.assertEqual(
                summary["metriken"]["treffer_gesamt"],
                repeated_summary["metriken"]["treffer_gesamt"],
            )
            self.assertEqual(
                summary["metriken"]["trefferquote_prozent"],
                repeated_summary["metriken"]["trefferquote_prozent"],
            )
            run_files = list((eval_dir / "laeufe").glob("*_v2.json"))
            self.assertEqual(len(run_files), 2)
            self.assertTrue(all(
                json.loads(path.read_text(encoding="utf-8"))["eval_version"] == 2
                for path in run_files
            ))
            self.assertEqual(baseline_v1.read_text(encoding="utf-8"), "unverändert")
            self.assertEqual(baseline_v2.read_text(encoding="utf-8"), "bestehende v2")

    def test_v2_accepts_an_alternate_eval_file_inside_eval_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            eval_dir = root / "eval"
            eval_dir.mkdir()
            (eval_dir / "fragen_de_v2_live.json").write_text(json.dumps([{
                "id": "L001",
                "kategorie": "gesammelt_fixture",
                "frage": "Was steht im Fixture?",
                "erwartete_stichwoerter": ["alpha", "beta"],
                "min_treffer": 2,
                "quelle_noetig": False,
                "fixture_text": "Der Alpha-Abschnitt nennt Beta als zweiten Prüfbegriff.",
                "fixture_quelle": "https://example.invalid/alpha",
            }]), encoding="utf-8")
            with patch.object(run_eval, "ROOT_DIR", root), \
                 patch.object(run_eval, "compute_validation_loss", return_value={"fixture": True}), \
                 patch.object(run_eval, "simulate_tet_response_v2", return_value=("Alpha und Beta", "KI", "retrieval")):
                summary = run_eval.run_benchmark(v2=True, fragen_datei="fragen_de_v2_live.json")
            self.assertEqual(summary["metriken"]["testfaelle_gesamt"], 1)
            self.assertEqual(len(list((eval_dir / "laeufe").glob("*_v2.json"))), 1)

    def test_alternate_eval_file_rejects_paths_and_v1_runs(self):
        with self.assertRaises(ValueError):
            run_eval.run_benchmark(v2=True, fragen_datei="../private.json")
        with self.assertRaises(ValueError):
            run_eval.run_benchmark(fragen_datei="fragen_de_v2_live.json")

    def test_v1_default_writes_timestamped_run_and_preserves_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            eval_dir = root / "eval"
            eval_dir.mkdir()
            (eval_dir / "fragen_de.json").write_text(json.dumps([{
                "id": 1,
                "kategorie": "smalltalk",
                "frage": "Hallo",
                "erwartete_stichwoerter": ["hallo"],
                "min_treffer": 1,
            }]), encoding="utf-8")
            baseline = eval_dir / "baseline.json"
            baseline.write_text("v1 erhalten", encoding="utf-8")
            with patch.object(run_eval, "ROOT_DIR", root), \
                 patch.object(run_eval, "compute_validation_loss", return_value={"fixture": True}), \
                 patch.object(run_eval, "simulate_tet_response", return_value=("Hallo!", "KI")):
                run_eval.run_benchmark()
            self.assertEqual(len(list((eval_dir / "laeufe").glob("*_v1.json"))), 1)
            self.assertEqual(baseline.read_text(encoding="utf-8"), "v1 erhalten")

    def test_baseline_write_is_explicit_and_refuses_existing_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            eval_dir = root / "eval"
            eval_dir.mkdir()
            (eval_dir / "fragen_de_v2.json").write_text(json.dumps([{
                "id": "S001",
                "kategorie": "smalltalk",
                "frage": "Hallo",
                "erwartete_stichwoerter": ["hallo"],
                "min_treffer": 1,
                "quelle_noetig": False,
            }]), encoding="utf-8")
            baseline_path = eval_dir / "baseline_v2b.json"
            baseline_path.write_text("nicht überschreiben", encoding="utf-8")
            with patch.object(run_eval, "ROOT_DIR", root):
                with self.assertRaises(FileExistsError):
                    run_eval.run_benchmark(v2=True, as_baseline=True, baseline_name="baseline_v2b.json")
            self.assertEqual(baseline_path.read_text(encoding="utf-8"), "nicht überschreiben")

    def test_baseline_flag_creates_only_missing_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            eval_dir = root / "eval"
            eval_dir.mkdir()
            (eval_dir / "fragen_de_v2.json").write_text(json.dumps([{
                "id": "S001",
                "kategorie": "smalltalk",
                "frage": "Hallo",
                "erwartete_stichwoerter": ["hallo"],
                "min_treffer": 1,
                "quelle_noetig": False,
            }]), encoding="utf-8")
            with patch.object(run_eval, "ROOT_DIR", root), \
                 patch.object(run_eval, "compute_validation_loss", return_value={"fixture": True}), \
                 patch.object(run_eval, "simulate_tet_response_v2", return_value=("Hallo!", "KI", "smalltalk")):
                run_eval.run_benchmark(v2=True, as_baseline=True, baseline_name="baseline_v2b.json")
            self.assertTrue((eval_dir / "baseline_v2b.json").is_file())

    def test_two_expected_keywords_require_two_hits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            eval_dir = root / "eval"
            eval_dir.mkdir()
            (eval_dir / "fragen_de_v2.json").write_text(json.dumps([{
                "id": "S001",
                "kategorie": "smalltalk",
                "frage": "Fixture prompt",
                "erwartete_stichwoerter": ["alpha", "beta"],
                "min_treffer": 2,
                "quelle_noetig": False,
            }]), encoding="utf-8")
            with patch.object(run_eval, "ROOT_DIR", root), \
                 patch.object(run_eval, "compute_validation_loss", return_value={"fixture": True}), \
                 patch.object(run_eval, "simulate_tet_response_v2", return_value=("alpha only", "KI", "smalltalk")):
                summary = run_eval.run_benchmark(v2=True)
            self.assertEqual(summary["metriken"]["treffer_gesamt"], 0)


if __name__ == "__main__":
    unittest.main()
