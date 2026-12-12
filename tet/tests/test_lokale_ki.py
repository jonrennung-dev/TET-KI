import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import ki
import pc_steuerung
import core.security as core_security
from core.tet_core import handle_command
import torch
import train_torch
import tools.vektor_gedaechtnis as vectors
from tokenizer import BPETokenizer
from torch_transformer import CausalSelfAttention, TETLanguageModel


class LokaleKiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.learned_path = Path(self.temp_dir.name) / "gelernt.txt"
        self.settings_path = Path(self.temp_dir.name) / "einstellungen.json"
        self.settings_path.write_text('{"allow_all_pc_actions": false}', encoding="utf-8")

        self.original_learned_file = ki.LEARNED_FILE
        self.original_pc_learned_file = pc_steuerung.LEARNED_FILE
        self.original_pc_settings_file = pc_steuerung.SETTINGS_FILE
        self.original_vector_paths = {
            name: getattr(vectors, name)
            for name in ("WISSEN_DATEI", "GELERNT_DATEI", "GEDAECHTNIS_DATEI", "GESAMMELT_DATEI")
        }
        self.original_vector_instance = vectors._gedaechtnis_instanz

        ki.LEARNED_FILE = self.learned_path
        pc_steuerung.LEARNED_FILE = self.learned_path
        pc_steuerung.SETTINGS_FILE = self.settings_path
        for name in self.original_vector_paths:
            setattr(vectors, name, Path(self.temp_dir.name) / f"{name.lower()}.txt")
        vectors._gedaechtnis_instanz = None

        # Keine realen Prozesse während der Tests starten
        self.popen_patcher = patch("subprocess.Popen")
        self.mock_popen = self.popen_patcher.start()

    def tearDown(self):
        self.popen_patcher.stop()
        ki.LEARNED_FILE = self.original_learned_file
        pc_steuerung.LEARNED_FILE = self.original_pc_learned_file
        pc_steuerung.SETTINGS_FILE = self.original_pc_settings_file
        for name, value in self.original_vector_paths.items():
            setattr(vectors, name, value)
        vectors._gedaechtnis_instanz = self.original_vector_instance
        self.temp_dir.cleanup()

    def test_bestaetigtes_lernen_ersetzt_alte_antwort(self):
        self.learned_path.write_text(
            "--- GEPRUEFT alt: Was ist Python? ---\n"
            "Frage: Was ist Python?\n"
            "Antwort: Alte Antwort.\n",
            encoding="utf-8",
        )
        self.assertTrue(ki.save_confirmed_learning("Was ist Python?", "Python ist eine Programmiersprache."))
        content = self.learned_path.read_text(encoding="utf-8")
        self.assertEqual(content.count("Frage: Was ist Python?"), 1)
        self.assertNotIn("Alte Antwort.", content)
        self.assertIn("Python ist eine Programmiersprache.", content)

    def test_lerninhalt_kann_geloescht_werden(self):
        ki.save_confirmed_learning("Was ist Python?", "Eine Programmiersprache.")
        self.assertIn("Python", ki.list_learned_entries())
        result = ki.delete_learned_entry("Python")
        self.assertIn("gelöscht", result)
        self.assertIn("Keine bestätigten", ki.list_learned_entries())

    def test_rnn_training_writes_candidate_and_preserves_original_checkpoint(self):
        corpus_dir = Path(self.temp_dir.name) / "code"
        corpus_dir.mkdir()
        source_text = "alpha beta gamma delta"
        (corpus_dir / "sample.py").write_text(source_text, encoding="utf-8")
        original_path = Path(self.temp_dir.name) / "modell.json"
        corpus, _ = ki.read_code_corpus(corpus_dir)
        training_text = corpus + "\n\n"
        original_model = ki.EigeneKI(sorted(set(training_text)), hidden_size=4)
        original_model.save(original_path)
        original_bytes = original_path.read_bytes()

        with patch.object(ki, "MODEL_FILE", original_path), \
             patch.object(ki, "LEARNED_FILE", Path(self.temp_dir.name) / "missing-learned.txt"), \
             patch.object(ki, "DIALOGUE_FILE", Path(self.temp_dir.name) / "missing-dialogue.txt"), \
             patch.object(ki.EigeneKI, "train") as train:
            candidate_model = ki.build_model(
                corpus_path=corpus_dir,
                epochs=1,
                target_errors=0,
                hidden_size=4,
            )

        candidates = list((Path(self.temp_dir.name) / "candidates").glob("modell_*.json"))
        self.assertEqual(len(candidates), 1)
        self.assertTrue(candidates[0].is_file())
        self.assertEqual(original_path.read_bytes(), original_bytes)
        self.assertEqual(candidate_model.hidden_size, 4)
        train.assert_called_once()

    def test_bad_transformer_probe_preserves_original_and_stops_before_training(self):
        checkpoint = Path(self.temp_dir.name) / "sprach_transformer.json"
        checkpoint.write_bytes(b"original checkpoint bytes")
        original_bytes = checkpoint.read_bytes()

        class DegradedModel:
            width = 128
            depth = 2
            block_size = 96
            hidden_width = 256

            def next_token_loss(self, text):
                return 9.0

        with patch.object(ki, "_build_language_corpus", return_value="A long enough local fixture corpus for a safe probe."), \
             patch.object(ki.PureLanguageTransformer, "load", return_value=DegradedModel()), \
             patch.object(ki.PureLanguageTransformer, "from_text") as create_model:
            with self.assertRaisesRegex(ValueError, "Originalcheckpoint bleibt unverändert"):
                ki.build_sprach_model(epochs=1, checkpoint=checkpoint)

        self.assertEqual(checkpoint.read_bytes(), original_bytes)
        create_model.assert_not_called()

    def test_transformer_training_saves_candidate_without_replacing_original(self):
        checkpoint = Path(self.temp_dir.name) / "sprach_transformer.json"
        checkpoint.write_bytes(b"original transformer bytes")
        original_bytes = checkpoint.read_bytes()

        class TrainingCandidate:
            width = 128
            depth = 2
            block_size = 96
            hidden_width = 256
            epoch = 0

            def next_token_loss(self, text):
                return 0.5

            def train(self, *args, **kwargs):
                return 0.5

            def save(self, path):
                path = Path(path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"new candidate weights")

        candidate_model = TrainingCandidate()
        with patch.object(ki, "_build_language_corpus", return_value="Local fixture corpus."), \
             patch.object(ki.PureLanguageTransformer, "load", return_value=candidate_model):
            result = ki.build_sprach_model(epochs=1, checkpoint=checkpoint)

        self.assertIs(result, candidate_model)
        candidates = list((Path(self.temp_dir.name) / "candidates").glob("sprach_transformer_*.json"))
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].read_bytes(), b"new candidate weights")
        self.assertEqual(checkpoint.read_bytes(), original_bytes)

    def test_torch_transformer_save_refuses_existing_checkpoint_files(self):
        model = object.__new__(ki.TETTransformer)
        for suffix, save_method in ((".json", model.save), (".pt", model.save_pt)):
            with self.subTest(suffix=suffix):
                checkpoint = Path(self.temp_dir.name) / f"protected{suffix}"
                checkpoint.write_bytes(b"original model bytes")
                original_bytes = checkpoint.read_bytes()
                with self.assertRaises(FileExistsError):
                    save_method(checkpoint)
                self.assertEqual(checkpoint.read_bytes(), original_bytes)

    def test_rnn_save_protects_original_and_refuses_existing_candidate(self):
        model = ki.EigeneKI(["a", "b", "c"], hidden_size=2)
        candidate = Path(self.temp_dir.name) / "candidate.json"
        model.save(candidate)
        original_bytes = candidate.read_bytes()

        with self.assertRaises(FileExistsError):
            model.save(candidate)
        self.assertEqual(candidate.read_bytes(), original_bytes)

        with patch.object(ki, "MODEL_FILE", candidate):
            with self.assertRaises(PermissionError):
                model.save(candidate, overwrite=True)

    def test_pure_transformer_save_refuses_existing_checkpoint(self):
        tokenizer = BPETokenizer()
        tokenizer.train("alpha beta alpha", num_merges=4)
        model = ki.PureLanguageTransformer(tokenizer, width=4, depth=1, block_size=8)
        checkpoint = Path(self.temp_dir.name) / "pure_candidate.json"
        model.save(checkpoint)
        original_bytes = checkpoint.read_bytes()

        with self.assertRaises(FileExistsError):
            model.save(checkpoint)
        self.assertEqual(checkpoint.read_bytes(), original_bytes)

    def test_torch_training_uses_original_as_source_and_saves_new_candidate(self):
        source_checkpoint = Path(self.temp_dir.name) / "tet_medium.pt"
        source_checkpoint.write_bytes(b"original torch checkpoint")
        original_bytes = source_checkpoint.read_bytes()

        class TrainingCandidate:
            def __init__(self):
                self.train = unittest.mock.Mock()
                self.save_pt = unittest.mock.Mock()

        candidate_model = TrainingCandidate()
        with patch.object(ki, "_TORCH_AVAILABLE", True), \
             patch.object(ki, "TORCH_MODEL_FILE", source_checkpoint), \
             patch.object(ki, "_build_language_corpus", return_value="Local fixture corpus."), \
             patch.object(ki, "TETTransformer") as transformer, \
             patch("ki_engine_torch.get_device", return_value=torch.device("cpu")):
            transformer.load.return_value = candidate_model
            result = ki.build_torch_model(epochs=1)

        self.assertIs(result, candidate_model)
        candidate_path = candidate_model.save_pt.call_args.args[0]
        self.assertNotEqual(Path(candidate_path), source_checkpoint)
        self.assertEqual(Path(candidate_path).parent, source_checkpoint.parent / "candidates")
        self.assertEqual(source_checkpoint.read_bytes(), original_bytes)
        candidate_model.train.assert_called_once()

    def test_torch_cli_resume_resolves_separate_candidate_and_rejects_overwrite(self):
        model_dir = Path(self.temp_dir.name) / "engine_modelle"
        model_dir.mkdir()
        source = model_dir / "tet_small.pt"
        source.write_bytes(b"original model checkpoint")
        original_bytes = source.read_bytes()

        resume_source, output_path = train_torch.resolve_training_paths(
            size="small",
            resume=True,
            model_dir=model_dir,
        )
        self.assertEqual(resume_source, source)
        self.assertNotEqual(output_path, source)
        self.assertEqual(output_path.parent, model_dir / "candidates")
        self.assertFalse(output_path.exists())
        self.assertEqual(source.read_bytes(), original_bytes)

        with self.assertRaises(FileExistsError):
            train_torch.resolve_training_paths(
                size="small",
                output=source,
                model_dir=model_dir,
            )

    def test_bpe_decode_gibt_unbekanntes_token_nur_einmal_aus(self):
        tokenizer = BPETokenizer()
        tokenizer.train("Hallo Welt Hallo", num_merges=10)
        self.assertEqual(tokenizer.decode([tokenizer.vocab["<unk>"]]), "<unk>")

    def test_bpe_roundtrip_erhaelt_leerzeichen(self):
        tokenizer = BPETokenizer()
        text = "Hallo  Welt\nTET"
        tokenizer.train(text, num_merges=10)
        self.assertEqual(tokenizer.decode(tokenizer.encode(text)), text)

    def test_lernen_mit_nur_einer_quelle_speichert_nichts(self):
        responses = [
            {"title": "Python", "extract": "Python ist eine Programmiersprache."},
            {"AbstractText": ""},
        ]
        with patch.object(pc_steuerung, "fetch_json", side_effect=responses):
            result = pc_steuerung.learn_topic("Python")
        self.assertIn("nicht gespeichert", result)
        self.assertFalse(self.learned_path.exists())

    def test_lernen_mit_zwei_quellen_speichert_geprueften_eintrag(self):
        responses = [
            {"title": "Python", "extract": "Python ist eine Programmiersprache."},
            {"AbstractText": "Python wird häufig für Softwareentwicklung verwendet."},
        ]
        original_learned_file = pc_steuerung.LEARNED_FILE
        pc_steuerung.LEARNED_FILE = self.learned_path
        try:
            with patch.object(pc_steuerung, "fetch_json", side_effect=responses):
                result = pc_steuerung.learn_topic("Python")
        finally:
            pc_steuerung.LEARNED_FILE = original_learned_file
        self.assertIn("2 Quellen", result)
        content = self.learned_path.read_text(encoding="utf-8")
        self.assertIn("GEPRÜFT AUS 2 QUELLEN", content)
        self.assertIn("Quelle 1", content)
        self.assertIn("Quelle 2", content)

    def test_lernen_mit_unpassenden_quellen_wird_abgelehnt(self):
        responses = [
            {"title": "KI", "extract": "Kaliumiodid ist eine chemische Verbindung aus Kalium und Iod."},
            {"AbstractText": "Das Dorf Ghazni liegt in Pakistan und ist ein Ort in der Provinz."},
        ]
        original_learned_file = pc_steuerung.LEARNED_FILE
        pc_steuerung.LEARNED_FILE = self.learned_path
        try:
            with patch.object(pc_steuerung, "fetch_json", side_effect=responses):
                result = pc_steuerung.learn_topic("Haushund")
        finally:
            pc_steuerung.LEARNED_FILE = original_learned_file
        self.assertIn("nicht gespeichert", result.lower())
        self.assertFalse(self.learned_path.exists())

    def test_erweiterter_lernkorpus_waechst_auf_zielgroesse(self):
        source_dir = Path(self.temp_dir.name) / "lernquelle"
        source_dir.mkdir()
        sample = "Python ist eine Programmiersprache. " * 2000
        (source_dir / "sample.txt").write_text(sample, encoding="utf-8")

        output_path = Path(self.temp_dir.name) / "wissen_erweitert.txt"
        total = ki.build_extended_training_corpus(
            target_bytes=4096,
            output_path=output_path,
            roots=[source_dir],
        )

        self.assertGreaterEqual(total, 4096)
        self.assertTrue(output_path.exists())
        self.assertIn("Python", output_path.read_text(encoding="utf-8"))

    def test_unbekannte_frage_bleibt_unbekannt(self):
        with patch.object(ki, "learned_answer", return_value=None):
            source, answer = ki.route_prompt("Welche Farbe hat der Quantenkobold Xyzz?")
        self.assertEqual(source, "lernen_nach_bestaetigung")
        self.assertIsNone(answer)

    def test_tet_trigger_prueft_nur_die_genaue_folge(self):
        self.assertTrue(ki.is_tet_trigger(["t", "e", "t"]))
        self.assertTrue(ki.is_tet_trigger(["x", "t", "e", "t"]))
        self.assertFalse(ki.is_tet_trigger(["t", "e", "x"]))
        self.assertFalse(ki.is_tet_trigger(["t", "e", "t", "a"]))

    def test_natuerlicher_befehl_wird_auf_allowlist_abgebildet(self):
        self.assertEqual(pc_steuerung.normalize_natural_command("Starte Rechner"), "/pc starte Rechner")
        self.assertEqual(pc_steuerung.normalize_natural_command("Klicke 10 20"), "/pc ui klick 10 20")

    def test_trockenlauf_fuehrt_nichts_aus(self):
        result = pc_steuerung.execute("/pc trockenlauf Starte Rechner")
        self.assertIn("noch nicht ausgeführt", result)
        self.assertIn("/pc starte Rechner", result)

    def test_workflow_ohne_bestaetigung_wird_abgelehnt(self):
        result = pc_steuerung.execute("/pc workflow /pc systeminfo; /pc starte rechner")
        self.assertIn("Bestätigung", result)

    def test_workflow_mit_zu_vielen_schritten_wird_abgelehnt(self):
        command = "/pc workflow " + "; ".join("/pc systeminfo" for _ in range(11))
        result = pc_steuerung.execute(command)
        self.assertIn("höchstens 10", result)

    def test_destructive_pc_commands_use_one_security_confirmation(self):
        commands = (
            "/pc loeschen datei.txt",
            "/pc verschieben quelle.txt ziel.txt",
            "/pc prozess beenden notepad.exe",
            "/pc herunterfahren",
        )
        with patch.object(core_security.GLOBAL_SECURITY, "is_allow_all_enabled", return_value=True), \
             patch.object(core_security.GLOBAL_SECURITY, "audit"), \
             patch.object(pc_steuerung.SECURITY, "is_blocked", return_value=False), \
             patch.object(pc_steuerung, "audit_action"):
            for command in commands:
                confirmations = []
                result = handle_command(
                    command,
                    context={"settings": {"auto_tools": False}},
                    confirm_callback=lambda action, text: confirmations.append((action, text)) or False,
                )
                with self.subTest(command=command):
                    self.assertEqual(len(confirmations), 1)
                    self.assertIn("Aktion wurde", result.text)

    def test_erlaubnis_einstellung_ueberspringt_bestaetigung_nicht_notaus(self):
        original_settings = core_security.SETTINGS_FILE
        original_app_settings = core_security.APP_SETTINGS_FILE
        settings_path = self.learned_path.with_name("einstellungen.json")
        core_security.APP_SETTINGS_FILE = settings_path.with_name("zentrale_einstellungen.json")
        settings_path.write_text('{"allow_all_pc_actions": true}', encoding="utf-8")
        core_security.SETTINGS_FILE = settings_path
        try:
            self.assertIsNone(pc_steuerung._confirm_or_deny("test", "/pc test", None))
            pc_steuerung.SECURITY.activate_emergency_stop("test")
            self.assertIn("Not-Aus", pc_steuerung._confirm_or_deny("test", "/pc test", None))
        finally:
            pc_steuerung.SECURITY.reset()
            core_security.SETTINGS_FILE = original_settings
            core_security.APP_SETTINGS_FILE = original_app_settings

    def test_intent_erkennt_befehl_frage_und_smalltalk(self):
        self.assertEqual(ki.classify_intent("Starte Rechner"), "befehl")
        self.assertEqual(ki.classify_intent("Wie funktioniert Python?"), "frage")
        self.assertEqual(ki.classify_intent("Hallo"), "smalltalk")
        self.assertEqual(ki.smalltalk_response("Danke"), "Gern geschehen!")

    def test_primäre_engine_waehlt_torch_und_faellt_auf_json_zurueck(self):
        with patch.object(ki, "_TORCH_AVAILABLE", True), \
             patch.object(ki, "TORCH_MODEL_FILE", Path(self.temp_dir.name) / "tet_medium.pt"), \
             patch.object(ki, "MODEL_FILE", Path(self.temp_dir.name) / "modell.json"), \
             patch("core.modelle.waehle_modell", return_value={"pfad": None, "quelle": "automatisch"}):
            torch_model = object()
            legacy_model = object()
            torch_path = Path(self.temp_dir.name) / "tet_medium.pt"
            torch_path.write_text("x", encoding="utf-8")
            with patch.object(ki, "TETTransformer") as mock_torch_class, \
                 patch.object(ki, "EigeneKI") as mock_legacy_class:
                mock_torch_class.load.return_value = torch_model
                mock_legacy_class.load.return_value = legacy_model

                self.assertIs(ki.load_primary_model(), torch_model)
                self.assertIs(ki.load_primary_model(fallback_to_legacy=True), torch_model)

                torch_path.unlink(missing_ok=True)
                (Path(self.temp_dir.name) / "modell.json").write_text("{}", encoding="utf-8")
                self.assertIs(ki.load_primary_model(), legacy_model)

    def test_primäre_engine_lädt_manuell_ausgewählten_checkpoint(self):
        selected_path = Path(self.temp_dir.name) / "tet_small.pt"
        selected_path.write_text("small", encoding="utf-8")
        with patch.object(ki, "_TORCH_AVAILABLE", True), \
             patch.object(ki, "TORCH_MODEL_FILE", Path(self.temp_dir.name) / "tet_medium.pt"), \
             patch("core.modelle.waehle_modell", return_value={
                 "pfad": str(selected_path), "quelle": "überschreibung"
             }), \
             patch.object(ki, "TETTransformer") as mock_torch_class:
            expected_model = object()
            mock_torch_class.load.return_value = expected_model

            self.assertIs(ki.load_primary_model(), expected_model)
            self.assertEqual(mock_torch_class.load.call_args.args[0], selected_path)

    def test_qwen_tool_decision_nur_fuer_aktiviertes_qwen(self):
        from core.modelle import QWEN_ID

        model = Mock(model_id="qwen2.5-0.5b-instruct")
        model.decide.return_value = {"type": "tool", "command": "/pc apps"}
        with patch("core.modelle.lese_override", return_value=QWEN_ID), \
             patch.object(ki, "load_primary_model", return_value=model) as load_model:
            self.assertEqual(ki.qwen_tool_decision("Liste meine Apps"), model.decide.return_value)
        load_model.assert_called_once_with(fallback_to_legacy=False)
        model.decide.assert_called_once_with("Liste meine Apps")

        with patch("core.modelle.lese_override", return_value=None), \
             patch.object(ki, "load_primary_model") as load_model:
            self.assertIsNone(ki.qwen_tool_decision("Liste meine Apps"))
        load_model.assert_not_called()

    def test_kv_cache_prefill_ohne_causal_mask_faellt_weg(self):
        attn = CausalSelfAttention(d_model=8, n_heads=2)
        x = torch.randn(1, 3, 8)
        with patch("ki_engine_torch.F.scaled_dot_product_attention") as mock_attention:
            mock_attention.return_value = x
            attn(x, kv_cache={}, start_pos=0)
        self.assertFalse(mock_attention.call_args.kwargs["is_causal"])
        self.assertIsNotNone(mock_attention.call_args.kwargs["attn_mask"])

    def test_generate_prefill_verwendet_letztes_prompt_token_als_start_pos(self):
        model = TETLanguageModel(vocab_size=16, d_model=8, n_heads=2, n_layers=1)
        calls = []

        def fake_forward(token_ids, kv_caches=None, start_pos=0):
            calls.append((token_ids.shape, start_pos, kv_caches is not None))
            batch, length = token_ids.shape
            logits = torch.zeros(batch, length, 16)
            logits[:, :, 0] = 1.0
            return logits

        with patch.object(model, "forward", side_effect=fake_forward), \
             patch("torch_transformer.sample_top_p", return_value=7):
            output = model.generate([1, 2, 3], max_new_tokens=1, temperature=0.8, top_p=0.9)

        self.assertEqual(output, [1, 2, 3, 7])
        self.assertEqual(calls[1][1], 2)


if __name__ == "__main__":
    unittest.main()
