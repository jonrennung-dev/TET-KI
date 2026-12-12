"""Regressionstests für den lokalen Datensammler ohne echte Netzwerkanfragen."""

import io
import json
import re
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

import sammler.indexer as indexer
import sammler.pipeline as pipeline
import sammler.robots as robots
import tools.vektor_gedaechtnis as vectors


class FakeHeaders:
    def get_content_type(self):
        return "text/html"

    def get_content_charset(self):
        return "utf-8"


class FakeResponse:
    def __init__(self, body=b"", status=200):
        self.body = body
        self.status = status
        self.headers = FakeHeaders()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def read(self, limit=-1):
        return self.body[:limit]

    def close(self):
        pass


class RobotsTests(unittest.TestCase):
    def test_user_agent_timeout_and_24_hour_cache(self):
        clock = [100.0]
        calls = []

        def fake_open(request, timeout):
            calls.append((request, timeout))
            return FakeResponse(b"User-agent: *\nAllow: /\n")

        limiter = robots.RobotsAndRateLimiter("TET/1.0 (contact@example.invalid) Python-urllib/3.13")
        with patch("sammler.robots.time.monotonic", side_effect=lambda: clock[0]), \
             patch("urllib.request.urlopen", side_effect=fake_open):
            limiter.get_parser("https://cache.example/page")
            limiter.get_parser("https://cache.example/other")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1], 10.0)
            self.assertEqual(calls[0][0].get_header("User-agent"), limiter.user_agent)
            clock[0] += robots.ROBOTS_CACHE_TTL + 1
            limiter.get_parser("https://cache.example/page")
        self.assertEqual(len(calls), 2)

    def test_404_allows_and_403_denies(self):
        def fake_open(request, timeout):
            if "missing" in request.full_url:
                code = 404
            elif "unauthorized" in request.full_url:
                code = 401
            else:
                code = 403
            raise HTTPError(request.full_url, code, "fixture", Message(), io.BytesIO())

        with patch("urllib.request.urlopen", side_effect=fake_open):
            self.assertTrue(robots.RobotsAndRateLimiter().can_fetch("https://missing.example/page"))
            self.assertFalse(robots.RobotsAndRateLimiter().can_fetch("https://unauthorized.example/page"))
            self.assertFalse(robots.RobotsAndRateLimiter().can_fetch("https://forbidden.example/page"))

    def test_network_error_fails_closed_and_is_not_cached(self):
        limiter = robots.RobotsAndRateLimiter()
        with patch("urllib.request.urlopen", side_effect=[TimeoutError("fixture"), FakeResponse(b"User-agent: *\nAllow: /\n")]) as opener:
            self.assertFalse(limiter.can_fetch("https://timeout.example/page"))
            self.assertNotIn("https://timeout.example", limiter._parsers)
            self.assertTrue(limiter.can_fetch("https://timeout.example/page"))
        self.assertEqual(opener.call_count, 2)

    def test_rate_limit_uses_at_least_two_seconds(self):
        clock = [50.0]
        limiter = robots.RobotsAndRateLimiter()

        def sleep(seconds):
            clock[0] += seconds

        with patch("sammler.robots.time.monotonic", side_effect=lambda: clock[0]), \
             patch("sammler.robots.time.sleep", side_effect=sleep):
            self.assertTrue(limiter.wait_for_rate_limit("https://rate.example/page", min_delay=0))
            self.assertTrue(limiter.wait_for_rate_limit("https://rate.example/other", min_delay=0))
        self.assertGreaterEqual(clock[0] - 50.0, 2.0)


class PipelineTests(unittest.TestCase):
    def test_clean_html_keeps_main_flow_and_lists_only_outside_excluded_blocks(self):
        html = """
        <html><head><title>Fixture</title></head><body>
        <nav><p>Navigationstext mit genügend vielen Wörtern muss entfernt werden.</p></nav>
        <div id="mw-content-text"><div class="mw-parser-output">
          <div class="hatnote"><p>Hinweistext mit ausreichend vielen Wörtern muss entfernt werden.</p></div>
          <div id="toc" class="toc"><p>Inhaltsverzeichnis mit ausreichend vielen Wörtern muss entfernt werden.</p></div>
          <p>Dieser Hauptabsatz enthält ausreichend viele Wörter und bleibt als Fließtext erhalten.</p>
          <span class="mw-editsection"><p>Bearbeiten Hinweis mit ausreichend vielen Wörtern wird entfernt.</p></span>
          <div class="thumbcaption"><p>Bildunterschrift mit ausreichend vielen Wörtern wird entfernt.</p></div>
          <div class="references"><p>Referenztext mit ausreichend vielen Wörtern wird entfernt.</p></div>
          <ol class="reflist"><li>Referenzliste mit ausreichend vielen Wörtern wird entfernt.</li></ol>
          <div class="navbox"><p>Navigationskasten mit ausreichend vielen Wörtern wird entfernt.</p></div>
          <table><tr><td>Tabellentext mit ausreichend vielen Wörtern wird entfernt.</td></tr></table>
          <ul><li>Dieser Listenpunkt außerhalb ausgeschlossener Bereiche bleibt als Inhalt erhalten.</li></ul>
        </div></div><footer><p>Fußzeilentext mit ausreichend vielen Wörtern muss entfernt werden.</p></footer>
        </body></html>
        """
        title, paragraphs = pipeline.clean_html(html)
        self.assertEqual(title, "Fixture")
        self.assertEqual(paragraphs, [
            "Dieser Hauptabsatz enthält ausreichend viele Wörter und bleibt als Fließtext erhalten.",
            "Dieser Listenpunkt außerhalb ausgeschlossener Bereiche bleibt als Inhalt erhalten.",
        ])

    def test_clean_html_skips_nested_navbox_divs_and_resumes_afterwards(self):
        html = """
        <main><div class="mw-parser-output">
          <div class="navbox"><div><div><p>Dieser verschachtelte Navigationsinhalt darf niemals in den Text gelangen.</p></div></div></div>
          <p>Dieser normale Absatz nach dem Navigationskasten muss wieder vollständig erfasst werden.</p>
        </div></main>
        """
        _, paragraphs = pipeline.clean_html(html)
        self.assertEqual(paragraphs, [
            "Dieser normale Absatz nach dem Navigationskasten muss wieder vollständig erfasst werden."
        ])

        def test_clean_html_skips_real_wikipedia_reference_and_template_style_markup(self):
                html = """
                <main><div class="mw-parser-output">
                    <p>Künstliche neuronale Netze wurden 1943 beschrieben<sup class="mw-ref reference"><a><span class="mw-reflink-text">[6]</span></a></sup> und sind ein Forschungsgebiet.</p>
                    <p>Python ([<style data-mw-deduplicate="TemplateStyles:r227981795">.mw-parser-output .IPA a{text-decoration:none}</style><span class="navigation-not-searchable"><span class="IPA">ˈpʰaɪθn̩</span></span>]) ist eine universell nutzbare Programmiersprache.</p>
                </div></main>
                """
                _, paragraphs = pipeline.clean_html(html)
                self.assertEqual(paragraphs[0], "Künstliche neuronale Netze wurden 1943 beschrieben und sind ein Forschungsgebiet.")
                self.assertNotIn("[6]", paragraphs[0])
                self.assertNotIn(".mw-parser-output", paragraphs[1])
                self.assertIn("ˈpʰaɪθn̩", paragraphs[1])

    def test_clean_html_skips_reference_sections_until_same_or_higher_heading(self):
        excluded_headings = [
            "Literatur", "Weblinks", "Einzelnachweise", "Siehe auch", "Anmerkungen", "Fußnoten", "Quellen"
        ]
        sections = []
        expected = []
        for index, heading in enumerate(excluded_headings):
            allowed = f"Hauptabsatz {index} bleibt nach dem ausgeschlossenen Bereich als normaler Fließtext erhalten."
            sections.append(
                f"<h2>{heading}</h2><p>Der Inhalt unter {heading} muss vollständig verworfen werden.</p>"
                f"<h3>Unterabschnitt</h3><p>Auch dieser tiefere Abschnitt bleibt ausgeschlossen.</p>"
                f"<h2>Weiterer Abschnitt {index}</h2><p>{allowed}</p>"
            )
            expected.append(allowed)
        html = f"<main><div class=\"mw-parser-output\">{''.join(sections)}</div></main>"
        _, paragraphs = pipeline.clean_html(html)
        self.assertEqual(paragraphs, expected)

    def test_configured_user_agent_requires_contact(self):
        with tempfile.TemporaryDirectory() as temp:
            settings_file = Path(temp) / "settings.json"
            settings_file.write_text(json.dumps({"sammler_kontakt": "tet@example.invalid"}), encoding="utf-8")
            with patch.object(pipeline, "SETTINGS_FILE", settings_file):
                user_agent = pipeline._configured_user_agent()
            self.assertRegex(user_agent, re.compile(r"^TET/1\.0 \(.+\) Python-urllib/\d+\.\d+$"))
            settings_file.write_text("{}", encoding="utf-8")
            with patch.object(pipeline, "SETTINGS_FILE", settings_file):
                self.assertIsNone(pipeline._configured_user_agent())

    def test_missing_contact_stops_before_robots(self):
        with patch.object(pipeline, "_configured_user_agent", return_value=None), \
             patch.object(pipeline.GLOBAL_ROBOTS, "can_fetch", side_effect=AssertionError("unexpected network path")):
            result = pipeline.run_collection_cycle()
        self.assertEqual(result["status"], "kontakt_fehlt")

    def test_redirect_handler_blocks_other_host(self):
        source = {"url": "https://allowed.example/wiki/page", "aktiv": True}
        handler = pipeline.SameHostRedirectHandler([source])
        with self.assertRaises(HTTPError):
            handler.redirect_request(
                Request(source["url"]), FakeResponse(), 302, "Found", Message(), "https://other.example/page"
            )

    def test_redirect_handler_logs_blocked_target(self):
        source = {"url": "https://allowed.example/wiki/page", "aktiv": True}
        target = "https://other.example/blocked-page"
        handler = pipeline.SameHostRedirectHandler([source])
        with self.assertLogs("tet.sammler.pipeline", level="WARNING") as captured:
            with self.assertRaises(HTTPError):
                handler.redirect_request(
                    Request(source["url"]), FakeResponse(), 302, "Found", Message(), target
                )
        self.assertIn(target, "\n".join(captured.output))

    def test_redirect_handler_allows_whitelisted_same_host(self):
        source = {"url": "https://allowed.example/wiki/page", "aktiv": True}
        handler = pipeline.SameHostRedirectHandler([source])
        redirected = handler.redirect_request(
            Request(source["url"]), FakeResponse(), 302, "Found", Message(), "https://allowed.example/wiki/page?view=1"
        )
        self.assertEqual(redirected.full_url, "https://allowed.example/wiki/page?view=1")

    def test_fetch_url_uses_contact_agent_timeout_and_redirect_handler(self):
        source = {"url": "https://allowed.example/wiki/page", "aktiv": True}

        class Opener:
            def open(self, request, timeout):
                self.request = request
                self.timeout = timeout
                return FakeResponse(b"<p>fixture</p>")

        opener = Opener()
        user_agent = "TET/1.0 (contact@example.invalid) Python-urllib/3.13"
        with patch("urllib.request.build_opener", return_value=opener) as build_opener:
            result = pipeline.fetch_url(source["url"], timeout=30, user_agent=user_agent, sources=[source])
        self.assertEqual(result, "<p>fixture</p>")
        self.assertEqual(opener.request.get_header("User-agent"), user_agent)
        self.assertEqual(opener.timeout, 10.0)
        self.assertIsInstance(build_opener.call_args.args[0], pipeline.SameHostRedirectHandler)

    def test_collection_skips_source_outside_whitelist(self):
        source = {"id": "outside", "url": "https://not-allowed.example/page", "aktiv": True}

        class Deduplicator:
            saved = False

            def save(self):
                self.saved = True

        with tempfile.TemporaryDirectory() as temp:
            dedup = Deduplicator()
            with patch.object(pipeline, "_configured_user_agent", return_value="TET/1.0 (x@y.invalid) Python-urllib/3.13"), \
                 patch.object(pipeline, "load_configured_sources", return_value=[source]), \
                 patch.object(pipeline, "Deduplicator", return_value=dedup), \
                 patch.object(pipeline, "STORAGE_DIR", Path(temp)), \
                 patch.object(pipeline, "is_url_allowed_by_whitelist", return_value=None), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "can_fetch", side_effect=AssertionError("robots must not run")), \
                 patch.object(pipeline, "fetch_url", side_effect=AssertionError("fetch must not run")):
                result = pipeline.run_collection_cycle(source_ids=["outside"])
        self.assertEqual(result["gesammelte_absätze"], 0)
        self.assertTrue(dedup.saved)

    def test_dedup_hashes_are_saved_when_record_write_fails(self):
        source = {"id": "fixture", "url": "https://allowed.example/wiki/page", "aktiv": True}

        class Deduplicator:
            saved = False
            seen = set()

            def is_seen(self, text):
                return text in self.seen

            def mark_seen(self, text):
                self.seen.add(text)

            def save(self):
                self.saved = True

        class FailingStorage:
            def open(self, *args, **kwargs):
                raise OSError("fixture write failure")

        with tempfile.TemporaryDirectory() as temp:
            dedup = Deduplicator()
            with patch.object(pipeline, "_configured_user_agent", return_value="TET/1.0 (x@y.invalid) Python-urllib/3.13"), \
                 patch.object(pipeline, "load_configured_sources", return_value=[source]), \
                 patch.object(pipeline, "Deduplicator", return_value=dedup), \
                 patch.object(pipeline, "STORAGE_DIR", Path(temp)), \
                 patch.object(pipeline, "STORAGE_FILE", FailingStorage()), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "can_fetch", return_value=True), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "wait_for_rate_limit", return_value=True), \
                 patch.object(pipeline, "fetch_url", return_value="fixture"), \
                 patch.object(pipeline, "clean_html", return_value=("Title", ["paragraph"])), \
                 patch.object(pipeline, "quality_rejection_reason", return_value=None):
                with self.assertRaises(OSError):
                    pipeline.run_collection_cycle(source_ids=["fixture"])
        self.assertTrue(dedup.saved)
        self.assertFalse(dedup.is_seen("paragraph"))

    def test_deduplicator_persists_and_rejects_repeated_text(self):
        with tempfile.TemporaryDirectory() as temp:
            cache_path = Path(temp) / "hashes.json"
            deduplicator = pipeline.Deduplicator(cache_path)
            self.assertFalse(deduplicator.is_seen("Ein wiederholter Absatz."))
            deduplicator.mark_seen("Ein wiederholter Absatz.")
            deduplicator.save()
            reloaded = pipeline.Deduplicator(cache_path)
            self.assertTrue(reloaded.is_seen("Ein wiederholter Absatz."))

    def test_collection_whitelist_license_and_hash_flush(self):
        source = {
            "id": "fixture",
            "url": "https://allowed.example/wiki/page",
            "name": "fixture",
            "kategorie": "wissen",
            "lizenz": "CC BY-SA 4.0",
            "aktiv": True,
        }

        class Deduplicator:
            def __init__(self):
                self.saved = False
                self.seen = set()

            def is_seen(self, text):
                return text in self.seen

            def mark_seen(self, text):
                self.seen.add(text)

            def save(self):
                self.saved = True

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dedup = Deduplicator()
            with patch.object(pipeline, "_configured_user_agent", return_value="TET/1.0 (x@y.invalid) Python-urllib/3.13"), \
                 patch.object(pipeline, "load_configured_sources", return_value=[source]), \
                 patch.object(pipeline, "Deduplicator", return_value=dedup), \
                 patch.object(pipeline, "STORAGE_DIR", root), \
                 patch.object(pipeline, "STORAGE_FILE", root / "records.jsonl"), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "can_fetch", return_value=True), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "wait_for_rate_limit", return_value=True), \
                 patch.object(pipeline, "fetch_url", return_value="fixture") as fetch, \
                 patch.object(pipeline, "clean_html", return_value=("Title", ["paragraph"])), \
                 patch.object(pipeline, "quality_rejection_reason", return_value=None):
                result = pipeline.run_collection_cycle(source_ids=["fixture"])
            record = json.loads((root / "records.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "erfolgreich")
        self.assertEqual(record["lizenz"], "CC BY-SA 4.0")
        self.assertTrue(dedup.saved)
        self.assertEqual(fetch.call_args.kwargs["sources"], [source])
        self.assertTrue(fetch.call_args.kwargs["user_agent"].startswith("TET/1.0 ("))

    def test_collection_accepts_paths_and_source_ids_and_returns_source_stats(self):
        sources = [
            {"id": "selected", "url": "https://allowed.example/selected", "aktiv": True},
            {"id": "ignored", "url": "https://ignored.example/page", "aktiv": True},
        ]
        paragraph = "Dieser ausgewählte Absatz wird für die Statistik und den Speicherpfad verwendet."

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            storage_dir = root / "collected"
            raw_html_dir = root / "raw_html"
            with patch.object(pipeline, "_configured_user_agent", return_value="TET/1.0 (x@y.invalid) Python-urllib/3.13"), \
                 patch.object(pipeline, "load_configured_sources", return_value=sources), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "can_fetch", return_value=True), \
                 patch.object(pipeline.GLOBAL_ROBOTS, "wait_for_rate_limit", return_value=True), \
                 patch.object(pipeline, "fetch_url", return_value="<html>selected</html>") as fetch, \
                 patch.object(pipeline, "clean_html", return_value=("Selected", [paragraph])), \
                 patch.object(pipeline, "quality_rejection_reason", return_value=None):
                result = pipeline.run_collection_cycle(
                    storage_dir=storage_dir,
                    raw_html_dir=raw_html_dir,
                    source_ids=["selected"],
                )

            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(fetch.call_args.args[0], sources[0]["url"])
            self.assertEqual((raw_html_dir / "selected.html").read_text(encoding="utf-8"), "<html>selected</html>")
            self.assertTrue((storage_dir / pipeline.STORAGE_FILE.name).is_file())
        self.assertEqual(result["gesammelte_absätze"], 1)
        self.assertEqual(len(result["quellen_statistik"]), 1)
        self.assertEqual(result["quellen_statistik"][0]["id"], "selected")
        self.assertEqual(result["quellen_statistik"][0]["gespeichert"], 1)

    def test_default_collection_selects_only_the_five_original_sources(self):
        source_ids = list(pipeline.DEFAULT_SOURCE_IDS)
        sources = [
            {"id": source_id, "url": f"https://{index}.example/page", "aktiv": True}
            for index, source_id in enumerate(source_ids)
        ]
        sources.append({"id": "wiki_deep_learning", "url": "https://extra.example/page", "aktiv": True})

        with tempfile.TemporaryDirectory() as temp:
            with patch.object(pipeline, "_configured_user_agent", return_value="TET/1.0 (x@y.invalid) Python-urllib/3.13"), \
                 patch.object(pipeline, "load_configured_sources", return_value=sources), \
                 patch.object(pipeline, "GLOBAL_ROBOTS") as robots_limiter, \
                 patch.object(pipeline, "fetch_url", return_value=None) as fetch:
                robots_limiter.can_fetch.return_value = True
                robots_limiter.wait_for_rate_limit.return_value = True
                result = pipeline.run_collection_cycle(storage_dir=Path(temp))

        self.assertEqual([call.args[0] for call in fetch.call_args_list], [source["url"] for source in sources[:5]])
        self.assertEqual([item["id"] for item in result["quellen_statistik"]], source_ids)

    def test_collection_aborts_before_a_sixth_page_fetch(self):
        sources = [
            {"id": f"source_{index}", "url": f"https://{index}.example/page", "aktiv": True}
            for index in range(6)
        ]

        with tempfile.TemporaryDirectory() as temp:
            with patch.object(pipeline, "_configured_user_agent", return_value="TET/1.0 (x@y.invalid) Python-urllib/3.13"), \
                 patch.object(pipeline, "load_configured_sources", return_value=sources), \
                 patch.object(pipeline, "GLOBAL_ROBOTS") as robots_limiter, \
                 patch.object(pipeline, "fetch_url", return_value=None) as fetch:
                robots_limiter.can_fetch.return_value = True
                robots_limiter.wait_for_rate_limit.return_value = True
                result = pipeline.run_collection_cycle(storage_dir=Path(temp), source_ids=[source["id"] for source in sources])

        self.assertEqual(fetch.call_count, 5)
        self.assertEqual(result["status"], "seitenlimit")
        self.assertEqual(result["quellen_statistik"][-1]["status"], "seitenlimit")

    def test_quality_filter_accepts_real_german_and_english(self):
        german = "Der Sammler prüft diese ausreichend lange deutsche Passage und speichert sie lokal."
        english = "The collector checks this sufficiently long English passage and stores it locally."
        self.assertTrue(pipeline.is_quality_content(german))
        self.assertTrue(pipeline.is_quality_content(english))

    def test_quality_filter_requires_twelve_percent_language_stopwords(self):
        below_threshold = (
            "Der neuronale Verarbeitungsschritt erzeugt reproduzierbare Klassifikationsmuster anhand lokaler "
            "Sensordaten, temporaler Merkmalsvektoren, stabiler Gewichtungsmatrizen sowie kategorialer Ausgaben."
        )
        above_threshold = (
            "Der Klassifikationsalgorithmus verarbeitet hochdimensionale Informationsrepräsentationen anhand "
            "lokaler Daten."
        )
        with patch.object(pipeline, "detect_language", return_value="deutsch"):
            self.assertEqual(pipeline.quality_rejection_reason(below_threshold), "sprache")
            self.assertIsNone(pipeline.quality_rejection_reason(above_threshold))

    def test_collected_index_and_opt_in_training_export(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            record_path = root / "daten" / "gesammelt_test" / "records.jsonl"
            record_path.parent.mkdir(parents=True)
            text = "Veyronium-Kristalle speichern Neralicht in abgeschirmten Siliziumkammern."
            record_path.write_text(
                json.dumps({"quelle": "https://example.invalid/neralicht", "text": text}) + "\n",
                encoding="utf-8",
            )
            old_corpus = root / "soup_training_corpus.txt"
            old_corpus.write_text("unverändert", encoding="utf-8")
            output_corpus = root / "korpus.txt"
            with patch.object(indexer, "COLLECTED_DATA_FILE", record_path), \
                 patch.object(indexer, "SOUP_TRAINING_CORPUS", old_corpus), \
                 patch.object(indexer, "COLLECTED_TRAINING_CORPUS", output_corpus), \
                 patch.object(vectors, "WISSEN_DATEI", root / "missing-wissen"), \
                 patch.object(vectors, "GELERNT_DATEI", root / "missing-gelernt"), \
                 patch.object(vectors, "GEDAECHTNIS_DATEI", root / "missing-memory"), \
                 patch.object(vectors, "GESAMMELT_DATEI", record_path):
                self.assertEqual(indexer.export_to_training_corpus(), 0)
                self.assertFalse(output_corpus.exists())
                memory = vectors.VektorGedaechtnis()
                self.assertEqual(indexer.index_into_vektor_gedaechtnis(memory), 1)
                hits = memory.suchen("Wofür speichern Veyronium-Kristalle Neralicht?", top_k=1, min_score=0.05)
                self.assertTrue(hits)
                self.assertEqual(hits[0]["quelle"], "https://example.invalid/neralicht")
                self.assertGreater(indexer.export_to_training_corpus(enabled=True), 0)
            self.assertEqual(old_corpus.read_text(encoding="utf-8"), "unverändert")
            self.assertIn(text, output_corpus.read_text(encoding="utf-8"))
            self.assertFalse((root / "daten" / "gesammelt" / "records.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
