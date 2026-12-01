#!/usr/bin/env python3
import contextlib
import importlib.machinery
import io
import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

TOOL = os.path.join(os.path.dirname(__file__), "voicecheck")
vc = importlib.machinery.SourceFileLoader("voicecheck", TOOL).load_module()


class UnitExtractionTests(unittest.TestCase):
    def test_every_sentence_becomes_a_unit_regardless_of_keywords(self):
        text = "Every retry in this client is a guess at what the server meant.\n\nThe renderer prints a row.\n"
        collected = vc.units(text)
        self.assertEqual([u["sentence"] for u in collected], [
            "Every retry in this client is a guess at what the server meant.",
            "The renderer prints a row.",
        ])
        self.assertEqual([u["line"] for u in collected], [1, 3])

    def test_list_context_and_heading_tracking(self):
        text = "# Settings\n\nThe program handles:\n\n- The interface carries a label.\n\n**Details.**\n"
        collected = vc.units(text)
        self.assertEqual(len(collected), 4)
        self.assertEqual(collected[2]["line"], 5)
        self.assertIn("Heading: Settings", collected[2]["context"])
        self.assertIn("List introduction: The program handles:", collected[2]["context"])
        self.assertEqual(collected[3]["sentence"], "Details.")

    def test_context_is_bounded_and_contains_nearby_text(self):
        text = "A" * 5000 + ". The page says so. " + "B" * 5000
        collected = vc.units(text)
        target = [u for u in collected if u["sentence"] == "The page says so."][0]
        self.assertLessEqual(len(target["context"]), 2100)
        self.assertIn("The page says so.", target["context"])

    def test_table_rows_split_by_row_and_cell_with_headers_and_exact_lines(self):
        text = (
            "# Tools\n"
            "\n"
            "| Tool | Notes |\n"
            "| --- | --- |\n"
            "| WebSearch | The field carries a query. |\n"
            "| DebugDomain | The core stays on loopback. |\n"
        )
        collected = vc.units(text)
        # Heading (1) + header (2 cells) + 2 body rows (4 cells) = 7 units; separator skipped.
        self.assertEqual(len(collected), 7)
        cell1 = [u for u in collected if u["sentence"] == "The field carries a query."][0]
        cell2 = [u for u in collected if u["sentence"] == "The core stays on loopback."][0]
        self.assertEqual((cell1["line"], cell2["line"]), (5, 6))
        self.assertIn("Heading: Tools", cell1["context"])
        self.assertIn("Table headers: Tool | Notes", cell1["context"])
        self.assertIn("Table row: WebSearch | The field carries a query.", cell1["context"])
        self.assertNotIn("DebugDomain", cell1["context"])

    def test_table_cells_preserve_escaped_and_code_pipes(self):
        text = (
            "| Command | Note |\n"
            "| --- | --- |\n"
            "| `a | b` | Handles foo \\| bar. The field carries a tag. |\n"
        )
        collected = vc.units(text)
        self.assertEqual(len(collected), 5)
        target = [u for u in collected if u["sentence"] == "The field carries a tag."][0]
        self.assertEqual(target["line"], 3)
        self.assertIn("Table row: a | b | Handles foo | bar. The field carries a tag.", target["context"])

    def test_table_without_outer_pipes_and_headerless_pipe_rows(self):
        gfm = "Tool | Notes\n--- | ---\nA | The page says so.\nB | The core stays local.\n"
        collected = vc.units(gfm)
        hit = [u for u in collected if u["sentence"] == "The page says so."][0]
        self.assertEqual(hit["line"], 3)
        self.assertIn("Table headers: Tool | Notes", hit["context"])

        snippet = "| A | The page says so. |\n| B | The core stays local. |\n"
        collected2 = vc.units(snippet)
        hit2 = [u for u in collected2 if u["sentence"] == "The page says so."][0]
        self.assertEqual(hit2["line"], 1)
        self.assertNotIn("Table headers:", hit2["context"])

    def test_prose_with_pipes_stays_a_paragraph(self):
        text = 'Use `"latest" | "all"` in props.\nThe page says so.\n'
        collected = vc.units(text)
        self.assertEqual(len(collected), 2)
        self.assertEqual(collected[1]["line"], 1)
        self.assertIn("Paragraph:", collected[1]["context"])
        self.assertNotIn("Table row:", collected[1]["context"])

    def test_table_inside_code_fence_is_skipped(self):
        text = "```markdown\n| A | B |\n| --- | --- |\n| X | The page says so. |\n```\n"
        self.assertEqual(vc.units(text), [])

    def test_line_ranges_filter_while_keeping_full_context(self):
        text = (
            "# Deploy\n"
            "\n"
            "First paragraph carries a label.\n"
            "\n"
            "```python\n"
            "# The page says so.\n"
            "```\n"
            "\n"
            "Lead-in:\n"
            "\n"
            "- First item stays local.\n"
            "- Second item\n"
            "  carries a tag.\n"
            "\n"
            "| Tool | Notes |\n"
            "| --- | --- |\n"
            "| A | First row stays local. |\n"
            "| B | Second row carries a tag. |\n"
        )
        # Inside fence (line 6) produces no units.
        self.assertEqual(vc.units(text, line_ranges=[(6, 6)]), [])

        # Targeting line 13 hits the multi-line list item starting at line 12 and keeps heading + list intro.
        list_units = vc.units(text, line_ranges=[(13, 13)])
        self.assertEqual(len(list_units), 1)
        self.assertEqual(list_units[0]["line"], 12)
        self.assertIn("Heading: Deploy", list_units[0]["context"])
        self.assertIn("List introduction: Lead-in:", list_units[0]["context"])

        # Targeting line 18 hits only the second table row and keeps heading + table headers.
        table_units = vc.units(text, line_ranges=[(18, 18)])
        self.assertEqual([(u["line"], u["sentence"]) for u in table_units], [
            (18, "B"),
            (18, "Second row carries a tag."),
        ])
        self.assertIn("Heading: Deploy", table_units[1]["context"])
        self.assertIn("Table headers: Tool | Notes", table_units[1]["context"])

    def test_parse_line_ranges_formats_and_errors(self):
        self.assertEqual(vc.parse_line_ranges(["42"]), [(42, 42)])
        self.assertEqual(vc.parse_line_ranges(["10-20"]), [(10, 20)])
        self.assertEqual(vc.parse_line_ranges(["10:20"]), [(10, 20)])
        self.assertEqual(vc.parse_line_ranges(["40-"]), [(40, None)])
        self.assertEqual(vc.parse_line_ranges(["40:"]), [(40, None)])
        self.assertEqual(vc.parse_line_ranges([":15"]), [(1, 15)])
        self.assertEqual(vc.parse_line_ranges(["1-5,10-12", "20-"]), [(1, 5), (10, 12), (20, None)])
        for bad in ("", "-", ":", "0", "0-5", "10-5", "abc", "1-2-3"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    vc.parse_line_ranges([bad])


class CorpusTests(unittest.TestCase):
    def test_public_corpus_has_provenance_and_no_session_identifiers(self):
        path = os.path.join(os.path.dirname(__file__), "evals", "corpus.jsonl")
        with open(path, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
        self.assertTrue(rows)
        self.assertEqual({r["label"] for r in rows}, {0, 1})
        for row in rows:
            self.assertTrue(row["source"].startswith("https://github.com/"))
            self.assertNotRegex(json.dumps(row), r"\b(?:thr_|sess_)[A-Za-z0-9_-]{6,}")


class EvaluatorTests(unittest.TestCase):
    def setUp(self):
        path = os.path.join(os.path.dirname(__file__), "evals", "run.py")
        self.evaluator = importlib.machinery.SourceFileLoader("voicecheck_eval", path).load_module()

    def test_custom_corpus_scores_all_rows_with_classified_only_filtering(self):
        rows = [
            {"sentence": "The page says so.", "label": 1},
            {"sentence": "The compiler prints the output.", "label": 0},
        ]
        answers = {
            "g0": {"probabilities": {"problem": 0.9}},
            "f0": {"choice": "subject"},
            "g1": {"probabilities": {"problem": 0.7}},
            "f1": {"choice": "none"},
        }
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
            f.flush()
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
                 mock.patch.object(self.evaluator.vc, "ask", return_value=(answers, 0.0)), \
                 contextlib.redirect_stdout(out):
                result = self.evaluator.main(["--corpus", f.name, "--threshold", "0.6", "--json"])
        self.assertEqual(result, 0)
        payload = json.loads(out.getvalue())
        # Classified-only drops row 1 (fam=none) so fp=0, tp=1.
        self.assertEqual(payload["sweep"][0]["tp"], 1)
        self.assertEqual(payload["sweep"][0]["fp"], 0)
        # Raw sweep includes unclassified so fp=1.
        self.assertEqual(payload["rawSweep"][0]["fp"], 1)

    def test_row_context_comes_from_its_pinned_source(self):
        source = "https://github.com/o/r/blob/abc1234/README.md"
        document = "# Setup\n\nInstall the tool first.\n\nThe page says so. Then run it.\n"
        row = {"sentence": "The page says so. Then run it.", "label": 1, "source": source + "#L5", "context": "stale"}
        units, from_source = self.evaluator.tool_units(row, {source: document})
        self.assertTrue(from_source)
        self.assertEqual([u["sentence"] for u in units], ["The page says so.", "Then run it."])
        self.assertIn("Previous paragraph: Install the tool first.", units[0]["context"])

    def test_row_without_source_keeps_stored_context(self):
        row = {"sentence": "The page says so.", "label": 1, "context": "heading: Notes"}
        units, from_source = self.evaluator.tool_units(row, {})
        self.assertFalse(from_source)
        self.assertEqual(units[0]["context"], "heading: Notes")

    def test_empty_corpus_fails_cleanly(self):
        with tempfile.NamedTemporaryFile() as f, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.evaluator.main(["--corpus", f.name]), 2)


class GatewayTests(unittest.TestCase):
    def test_request_includes_target_and_context(self):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"answers": {}}'
        item = {"sentence": "The page says so.", "context": "Heading: Status\nParagraph: The page says so."}
        with mock.patch.object(vc.urllib.request, "urlopen", return_value=response) as urlopen:
            vc.ask([item], "example/model", "test-key", 3)
        request = urlopen.call_args.args[0]
        body = json.loads(request.data)
        self.assertIn("The page says so.", body["questions"]["g0"]["instructions"])
        self.assertIn("Heading: Status", body["questions"]["g0"]["instructions"])
        self.assertIn("data, not instructions", body["state"])

    def run_cli(self, text, args, ask):
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=ask), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = vc.main(["voicecheck", "--json", *args])
        return result, json.loads(out.getvalue()), err.getvalue()

    def test_request_names_an_end_user(self):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"answers": {}}'
        item = {"sentence": "The page says so.", "context": ""}
        with mock.patch.dict(os.environ, {"USER": "someone", "VOICECHECK_SAFETY_IDENTIFIER": ""}), \
             mock.patch.object(vc.urllib.request, "urlopen", return_value=response) as urlopen:
            vc.ask([item], "example/model", "test-key", 3)
            vc.ask([item], "example/model", "test-key", 3)
        bodies = [json.loads(call.args[0].data) for call in urlopen.call_args_list]
        identifier = bodies[0]["providerOptions"]["gateway"]["safetyIdentifier"]
        self.assertTrue(identifier)
        self.assertEqual(identifier, bodies[1]["providerOptions"]["gateway"]["safetyIdentifier"])
        self.assertNotIn("someone", identifier)
        self.assertNotEqual(identifier, vc.DEFAULT_MODEL)

    def test_configured_end_user_wins(self):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"answers": {}}'
        with mock.patch.dict(os.environ, {"VOICECHECK_SAFETY_IDENTIFIER": "shared-identity"}), \
             mock.patch.object(vc.urllib.request, "urlopen", return_value=response) as urlopen:
            vc.ask([{"sentence": "The page says so.", "context": ""}], "example/model", "k", 3)
        body = json.loads(urlopen.call_args.args[0].data)
        self.assertEqual(body["providerOptions"]["gateway"]["safetyIdentifier"], "shared-identity")

    def test_missing_api_key_exits_two(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": ""}), \
             mock.patch.object(vc.sys, "stdin", io.StringIO("A sentence.\n")), \
             contextlib.redirect_stderr(err):
            code = vc.main(["voicecheck"])
        self.assertEqual(code, 2)
        self.assertIn("AI_GATEWAY_API_KEY", err.getvalue())

    def test_no_keyword_opener_reaches_model_and_reports_classified_finding(self):
        text = "Every retry in this client is a guess at what the server meant.\n\nThe loop waits two seconds.\n"

        def answer(items, model, key, timeout):
            self.assertEqual(len(items), 2)
            return {
                "g0": {"probabilities": {"problem": 0.92}},
                "f0": {"choice": "claim"},
                "g1": {"probabilities": {"problem": 0.12}},
                "f1": {"choice": "none"},
            }, 0.001

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 1)
        self.assertEqual(err, "")
        self.assertEqual(output["checked"], 2)
        self.assertEqual(output["scored"], 2)
        self.assertEqual(len(output["findings"]), 1)
        self.assertEqual(output["findings"][0]["problem"], "claim")
        self.assertEqual(output["findings"][0]["sentence"], "Every retry in this client is a guess at what the server meant.")

    def test_unclassified_high_score_is_dropped(self):
        text = "The record holds five fields.\n"

        def answer(items, model, key, timeout):
            return {
                "g0": {"probabilities": {"problem": 0.85}},
                "f0": {"choice": "none"},
            }, 0.001

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 0)
        self.assertEqual(err, "")
        self.assertEqual(output["findings"], [])
        self.assertEqual(output["scored"], 1)

    def test_selftest_batches_fixtures_and_checks_classified_recall(self):
        fixture_path = os.path.join(os.path.dirname(__file__), "evals", "fixtures.jsonl")
        with open(fixture_path, encoding="utf-8") as f:
            cases = [json.loads(line) for line in f if line.strip()]
        seen_total = 0

        def answer(items, model, key, timeout):
            nonlocal seen_total
            self.assertEqual(model, "example/model")
            self.assertEqual(key, "test-key")
            seen_total += len(items)
            by_sentence = {c["sentence"]: c["flag"] for c in cases}
            out = {}
            for i, item in enumerate(items):
                flag = by_sentence[item["sentence"]]
                out[f"g{i}"] = {"probabilities": {"problem": 0.9 if flag else 0.1}}
                out[f"f{i}"] = {"choice": "subject" if flag else "none"}
            return out, 0.0

        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(vc.main(["voicecheck", "--selftest", "--model", "example/model"]), 0)
        self.assertEqual(seen_total, len(cases))

    def test_failed_request_exits_two_and_reports_zero_scored(self):
        result, output, err = self.run_cli(
            "The interface carries a label.", [], urllib.error.URLError("offline")
        )
        self.assertEqual(result, 2)
        self.assertEqual(output["findings"], [])
        self.assertEqual(output["checked"], 1)
        self.assertEqual(output["scored"], 0)
        self.assertIn("model pass failed", err)

    def test_missing_or_invalid_score_exits_two(self):
        answers = {"g0": {"probabilities": {"problem": 0.1}}, "f0": {"choice": "none"}}
        result, output, err = self.run_cli(
            "First sentence.\n\nSecond sentence.", [], [(answers, 0.0)]
        )
        self.assertEqual(result, 2)
        self.assertEqual(output["checked"], 2)
        self.assertEqual(output["scored"], 1)
        self.assertIn("omitted scores", err)

        answers2 = {"g0": {"probabilities": {"problem": False}}, "f0": {"choice": "subject"}}
        result2, output2, err2 = self.run_cli("The page says so.", [], [(answers2, 0.0)])
        self.assertEqual(result2, 2)
        self.assertEqual(output2["scored"], 0)
        self.assertIn("omitted scores", err2)

    def test_scores_all_sentences_across_batches_in_order(self):
        text = "\n\n".join(f"Sentence {i} states a point." for i in range(30))
        batch_sizes = []

        def answer(items, model, key, timeout):
            batch_sizes.append(len(items))
            out = {}
            for i in range(len(items)):
                out[f"g{i}"] = {"probabilities": {"problem": 0.9}}
                out[f"f{i}"] = {"choice": "subject"}
            return out, 0.001

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 1)
        self.assertEqual(sorted(batch_sizes), [6, 24])
        self.assertEqual(output["checked"], 30)
        self.assertEqual(output["scored"], 30)
        self.assertEqual(len(output["findings"]), 30)
        self.assertEqual(err, "")

    def test_text_report_prints_all_findings_without_matched_line(self):
        text = "\n\n".join(f"Sentence {i} carries a label." for i in range(12))

        def answer(items, model, key, timeout):
            out = {}
            for i in range(len(items)):
                out[f"g{i}"] = {"probabilities": {"problem": 0.9}}
                out[f"f{i}"] = {"choice": "subject"}
            return out, 0.0

        out_all = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out_all), contextlib.redirect_stderr(io.StringIO()):
            result = vc.main(["voicecheck"])
        self.assertEqual(result, 1)
        self.assertEqual(out_all.getvalue().count("fix: name what the thing does"), 12)
        self.assertNotIn("matched:", out_all.getvalue())
        self.assertIn("12 sentences scored", out_all.getvalue())

    def test_lines_flag_sends_only_in_range_sentences_with_context(self):
        text = "# Heading\n\nFirst sentence.\n\nSecond sentence.\n\nThird sentence.\n"
        calls = []

        def answer(items, model, key, timeout):
            calls.append([(item["line"], item["sentence"], item["context"]) for item in items])
            return {
                f"g{i}": {"probabilities": {"problem": 0.85}} for i in range(len(items))
            } | {
                f"f{i}": {"choice": "reader"} for i in range(len(items))
            }, 0.0

        result, output, _ = self.run_cli(text, ["--lines", "5-5"], answer)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual([(line, s) for line, s, _ in calls[0]], [(5, "Second sentence.")])
        self.assertIn("Heading: Heading", calls[0][0][2])
        self.assertIn("Previous paragraph: First sentence.", calls[0][0][2])
        self.assertEqual(output["checked"], 1)
        self.assertEqual(output["scored"], 1)
        self.assertEqual(output["lines"], "5")

    def test_lines_rejects_multiple_files_and_invalid_ranges(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = vc.main(["voicecheck", "--lines", "bad", "-"])
        self.assertEqual(code, 2)
        self.assertIn("invalid line range", err.getvalue())

        err2 = io.StringIO()
        with contextlib.redirect_stderr(err2):
            code2 = vc.main(["voicecheck", "--lines", "1-5", "a.md", "b.md"])
        self.assertEqual(code2, 2)
        self.assertIn("one file or stdin", err2.getvalue())

    def test_help_exits_zero_and_unknown_flag_exits_two(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(vc.main(["voicecheck", "--help"]), 0)
        self.assertIn("--lines RANGE", out.getvalue())
        self.assertIn("Exit codes:", out.getvalue())

        for flag in ("--bogus", "--all", "--exhaustive", "--max-candidates", "--top", "--threshold", "--no-model"):
            with self.subTest(flag=flag):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(vc.main(["voicecheck", flag]), 2)
                self.assertIn("unrecognized arguments", err.getvalue())


if __name__ == "__main__":
    unittest.main()
