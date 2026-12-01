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


class CandidateTests(unittest.TestCase):
    def test_tics_are_candidates_in_any_case(self):
        cases = {
            "The interface CARRIES a label.": "carry",
            "A plugin names an icon.": "name verb",
            "The component owns deletion.": "component ownership",
            "The core stays on loopback.": "state phrasing",
            "The cookies remain isolated.": "state phrasing",
            "The daemon retains its key.": "state phrasing",
            "The page says so.": "says so",
            "The selectors are validated.": "passive voice",
            "The runner accepts a source, not a destination.": "X, not Y",
            "Observed: version 1.": "evidence framing",
            "The release is gated on approval.": "gating word",
            "The rule holds: eight tests pass.": "verdict verb",
            "Status: first draft.": "draft byline",
            "The list uses Alpha · Beta.": "mid-dot chain",
            "Those excerpts leave the machine through AI Gateway.": "data motion",
            "Your keys never travel off the device.": "data motion",
            "A rate limit during the recheck read as \"outside the directories\".": "reads as",
            "A timeout was read as a denial.": "reads as",
            "The density reads as heavy.": "reads as",
            "The pattern is read as a bug by most reviewers.": "reads as",
            "With Agent Automations, the pane gains Overview and Settings.": "gains",
            "The sidebar gained a search box in this release.": "gains",
            "The pane will gain a toolbar.": "gains",
            "Two things I'd like from you:": "count lead-in",
            "A few notes on the rollout:": "count lead-in",
            "Three tests fail:": "count lead-in",
        }
        for sentence, expected in cases.items():
            with self.subTest(sentence=sentence):
                found, examined = vc.candidates(sentence)
                self.assertEqual(examined, 1)
                self.assertIn(expected, found[0]["matched"])

    def test_accepted_wording_is_not_a_word_specific_candidate(self):
        for sentence in (
            "The panel surfaces errors.",
            "The SDK exposes its controls.",
            "The only plugin-owned route is a navPanel.",
            "Name the file README.md.",
            "Deletion is deliberately left to the CLI after stopping agents.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(vc.candidates(sentence)[0], [])

    def test_bold_fragment_and_list_context(self):
        text = "# Settings\n\nThe program handles:\n\n- The interface carries a label.\n\n**Details.**\n"
        found, examined = vc.candidates(text)
        self.assertEqual(examined, 4)
        self.assertEqual(found[0]["line"], 5)
        self.assertIn("Heading: Settings", found[0]["context"])
        self.assertIn("List introduction: The program handles:", found[0]["context"])
        self.assertIn("bold fragment", found[1]["matched"])

    def test_emphasis_lead_in_only_applies_to_the_opening_sentence(self):
        found, _ = vc.candidates("**Result**: The panel carries a label. The page says so.")
        self.assertIn("emphasis lead-in", found[0]["matched"])
        self.assertNotIn("emphasis lead-in", found[1]["matched"])

    def test_context_is_bounded_and_contains_nearby_text(self):
        text = "A" * 5000 + ". The page says so. " + "B" * 5000
        found, _ = vc.candidates(text)
        self.assertEqual(len(found), 1)
        self.assertLessEqual(len(found[0]["context"]), 2100)
        self.assertIn("The page says so.", found[0]["context"])

    def test_physical_carry_is_candidate_for_model_to_decide(self):
        found, _ = vc.candidates("A courier carries a parcel.")
        self.assertIn("carry", found[0]["matched"])

    def test_table_rows_split_by_row_and_cell_with_headers_and_exact_lines(self):
        text = (
            "# Tools\n"
            "\n"
            "| Tool | Notes |\n"
            "| --- | --- |\n"
            "| WebSearch | The field carries a query. |\n"
            "| DebugDomain | The core stays on loopback. |\n"
        )
        found, examined = vc.candidates(text)
        # Heading (1) + header (2 cells) + 2 body rows (4 cells) = 7 units; separator skipped.
        self.assertEqual(examined, 7)
        self.assertEqual([(f["line"], f["sentence"]) for f in found], [
            (5, "The field carries a query."),
            (6, "The core stays on loopback."),
        ])
        self.assertIn("Heading: Tools", found[0]["context"])
        self.assertIn("Table headers: Tool | Notes", found[0]["context"])
        self.assertIn("Table row: WebSearch | The field carries a query.", found[0]["context"])
        self.assertNotIn("DebugDomain", found[0]["context"])

    def test_table_cells_preserve_escaped_and_code_pipes(self):
        text = (
            "| Command | Note |\n"
            "| --- | --- |\n"
            "| `a | b` | Handles foo \\| bar. The field carries a tag. |\n"
        )
        found, examined = vc.candidates(text)
        self.assertEqual(examined, 5)  # Command, Note, `a | b`, Handles foo | bar., The field carries a tag.
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["line"], 3)
        self.assertEqual(found[0]["sentence"], "The field carries a tag.")
        self.assertIn("Table row: a | b | Handles foo | bar. The field carries a tag.", found[0]["context"])

    def test_table_without_outer_pipes_and_headerless_pipe_rows(self):
        gfm = "Tool | Notes\n--- | ---\nA | The page says so.\nB | The core stays local.\n"
        found, _ = vc.candidates(gfm)
        self.assertEqual([(f["line"], f["sentence"]) for f in found], [
            (3, "The page says so."),
            (4, "The core stays local."),
        ])
        self.assertIn("Table headers: Tool | Notes", found[0]["context"])

        snippet = "| A | The page says so. |\n| B | The core stays local. |\n"
        found2, _ = vc.candidates(snippet)
        self.assertEqual([(f["line"], f["sentence"]) for f in found2], [
            (1, "The page says so."),
            (2, "The core stays local."),
        ])
        self.assertNotIn("Table headers:", found2[0]["context"])

    def test_prose_with_pipes_stays_a_paragraph(self):
        text = 'Use `"latest" | "all"` in props.\nThe page says so.\n'
        found, examined = vc.candidates(text)
        self.assertEqual(examined, 2)
        self.assertEqual(found[0]["line"], 1)
        self.assertIn("Paragraph:", found[0]["context"])
        self.assertNotIn("Table row:", found[0]["context"])

    def test_table_inside_code_fence_is_skipped(self):
        text = "```markdown\n| A | B |\n| --- | --- |\n| X | The page says so. |\n```\n"
        found, examined = vc.candidates(text)
        self.assertEqual(examined, 0)
        self.assertEqual(found, [])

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
        # Inside fence (line 6) produces no examined sentences.
        found_fence, examined_fence = vc.candidates(text, line_ranges=[(6, 6)])
        self.assertEqual((found_fence, examined_fence), ([], 0))

        # Targeting line 13 hits the multi-line list item starting at line 12 and keeps heading + list intro.
        found_list, examined_list = vc.candidates(text, line_ranges=[(13, 13)])
        self.assertEqual(examined_list, 1)
        self.assertEqual(found_list[0]["line"], 12)
        self.assertIn("Heading: Deploy", found_list[0]["context"])
        self.assertIn("List introduction: Lead-in:", found_list[0]["context"])

        # Targeting line 18 hits only the second table row and keeps heading + table headers.
        found_table, examined_table = vc.candidates(text, line_ranges=[(18, 18)])
        self.assertEqual(examined_table, 2)
        self.assertEqual([(f["line"], f["sentence"]) for f in found_table], [(18, "Second row carries a tag.")])
        self.assertIn("Heading: Deploy", found_table[0]["context"])
        self.assertIn("Table headers: Tool | Notes", found_table[0]["context"])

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

    def test_custom_corpus_needs_no_matched_metadata(self):
        rows = [{"sentence": "The page says so.", "label": 1},
                {"sentence": "The compiler prints the output.", "label": 0}]
        answers = {"g0": {"probabilities": {"problem": 0.9}},
                   "g1": {"probabilities": {"problem": 0.1}}}
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
            f.flush()
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
                 mock.patch.object(self.evaluator.vc, "ask", return_value=(answers, 0.0)), \
                 contextlib.redirect_stdout(out):
                result = self.evaluator.main(["--corpus", f.name, "--threshold", "0"])
        self.assertEqual(result, 0)
        self.assertIn("0.00", out.getvalue())

    def test_row_context_comes_from_its_pinned_source(self):
        source = "https://github.com/o/r/blob/abc1234/README.md"
        document = "# Setup\n\nInstall the tool first.\n\nThe page says so. Then run it.\n"
        row = {"sentence": "The page says so. Then run it.", "label": 1, "source": source + "#L5", "context": "stale"}
        units, from_source = self.evaluator.tool_units(row, {source: document})
        self.assertTrue(from_source)
        self.assertEqual([u["sentence"] for u in units], ["The page says so.", "Then run it."])
        self.assertIn("Previous paragraph: Install the tool first.", units[0]["context"])
        self.assertIn("says so", units[0]["matched"])
        self.assertEqual(units[1]["matched"], [])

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

    def test_selftest_sends_the_requested_model(self):
        fixture_path = os.path.join(os.path.dirname(__file__), "evals", "fixtures.jsonl")
        with open(fixture_path, encoding="utf-8") as f:
            cases = [json.loads(line) for line in f if line.strip()]

        def answer(items, model, key, timeout):
            self.assertEqual(model, "example/model")
            self.assertEqual(key, "test-key")
            self.assertEqual(len(items), len(cases))
            return {f"g{i}": {"probabilities": {"problem": float(case["flag"])}}
                    for i, case in enumerate(cases)}, 0.0

        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=answer) as ask, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(vc.main(["voicecheck", "--selftest", "--model", "example/model"]), 0)
        self.assertEqual(ask.call_count, 1)

    def test_failed_request_does_not_report_clean(self):
        result, output, err = self.run_cli(
            "The interface carries a label.", [], urllib.error.URLError("offline")
        )
        self.assertEqual(result, 1)
        self.assertEqual(len(output["findings"]), 1)
        self.assertEqual(output["findings"][0]["confidence"], 0)
        self.assertIn("model pass failed", err)

    def test_missing_answer_falls_back_for_that_candidate(self):
        answers = {"g0": {"probabilities": {"problem": 0.1}}}
        result, output, err = self.run_cli(
            "The interface carries a label.\n\nThe page says so.", [], [(answers, 0.0)]
        )
        self.assertEqual(result, 1)
        self.assertEqual([f["sentence"] for f in output["findings"]], ["The page says so."])
        self.assertIn("omitted candidate scores", err)

    def test_invalid_probability_falls_back_for_that_candidate(self):
        answers = {"g0": {"probabilities": {"problem": False}}}
        result, output, err = self.run_cli("The page says so.", [], [(answers, 0.0)])
        self.assertEqual(result, 1)
        self.assertEqual(output["findings"][0]["confidence"], 0)
        self.assertIn("omitted candidate scores", err)

    def test_scores_all_phrase_hits_across_batches(self):
        text = "\n\n".join(f"Sentence {i} carries a label." for i in range(30))
        batch_sizes = []

        def answer(items, model, key, timeout):
            batch_sizes.append(len(items))
            return {
                f"g{i}": {"probabilities": {"problem": 0.9}}
                for i in range(len(items))
            }, 0.001

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 1)
        self.assertEqual(batch_sizes, [24, 6])
        self.assertEqual(len(output["findings"]), 30)
        self.assertEqual(err, "")

    def test_text_report_prints_all_findings_by_default_and_top_limits(self):
        text = "\n\n".join(f"Sentence {i} carries a label." for i in range(12))

        def answer(items, model, key, timeout):
            return {
                f"g{i}": {"probabilities": {"problem": 0.9}}
                for i in range(len(items))
            }, 0.0

        out_all = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out_all), contextlib.redirect_stderr(io.StringIO()):
            result = vc.main(["voicecheck"])
        self.assertEqual(result, 1)
        self.assertEqual(out_all.getvalue().count("matched: carry"), 12)
        self.assertNotIn("omitted", out_all.getvalue())

        out_top = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out_top), contextlib.redirect_stderr(io.StringIO()):
            result = vc.main(["voicecheck", "--top", "5"])
        self.assertEqual(result, 1)
        self.assertEqual(out_top.getvalue().count("matched: carry"), 5)
        self.assertIn("7 more finding(s) omitted (--top 5)", out_top.getvalue())

    def test_text_report_labels_unscored_findings(self):
        out = io.StringIO()
        with mock.patch.object(vc.sys, "stdin", io.StringIO("The interface carries a label.\n")), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            result = vc.main(["voicecheck", "--no-model"])
        self.assertEqual(result, 1)
        self.assertIn("(unscored)", out.getvalue())
        self.assertNotIn("(0.00)", out.getvalue())

    def test_lines_flag_filters_candidates_and_skips_out_of_range_model_calls(self):
        text = "The interface carries a label.\n\nClean sentence.\n\nThe page says so.\n"
        calls = []

        def answer(items, model, key, timeout):
            calls.append([item["sentence"] for item in items])
            return {f"g{i}": {"probabilities": {"problem": 0.9}} for i in range(len(items))}, 0.0

        # Range covers only the clean paragraph: model is not called.
        result, output, _ = self.run_cli(text, ["--lines", "3-3"], answer)
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])
        self.assertEqual(output["checked"], 1)
        self.assertEqual(output["lines"], "3")

        # Range covers the last line: only that candidate is sent and keeps line 5.
        result2, output2, _ = self.run_cli(text, ["--lines", "5-"], answer)
        self.assertEqual(result2, 1)
        self.assertEqual(calls, [["The page says so."]])
        self.assertEqual(output2["findings"][0]["line"], 5)
        self.assertEqual(output2["lines"], "5-")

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

        for flag in ("--bogus", "--all", "--exhaustive", "--max-candidates"):
            with self.subTest(flag=flag):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(vc.main(["voicecheck", flag]), 2)
                self.assertIn("unrecognized arguments", err.getvalue())


if __name__ == "__main__":
    unittest.main()
