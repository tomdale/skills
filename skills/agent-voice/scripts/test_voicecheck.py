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
        # Code-span-only cell `a | b` is skipped as a prose unit, but stays in row context.
        self.assertEqual(len(collected), 4)
        target = [u for u in collected if u["sentence"] == "The field carries a tag."][0]
        self.assertEqual(target["line"], 3)
        self.assertIn("Table row: a | b | Handles foo | bar. The field carries a tag.", target["context"])

    def test_code_span_only_units_are_skipped_while_keeping_context(self):
        text = (
            "## `voicecheck`\n"
            "\n"
            "- `npm test`\n"
            "- Run `npm test` before pushing.\n"
            "\n"
            "| Category | Meaning | Example |\n"
            "| --- | --- | --- |\n"
            "| `ai-tic` | Overused verbs | `The launch is gated on approval.` / `The pane gains Overview.` |\n"
            "| [`fixtures.jsonl`](evals/fixtures.jsonl) (`voicecheck --selftest`) | Unit suite | `The core stays on loopback.` |\n"
        )
        collected = vc.units(text)
        sents = [u["sentence"] for u in collected]
        self.assertEqual(sents, [
            "Run npm test before pushing.",
            "Category",
            "Meaning",
            "Example",
            "Overused verbs",
            "Unit suite",
        ])
        # Code-span-only heading still populates Heading context for later prose and tables.
        self.assertIn("Heading: voicecheck", collected[0]["context"])
        meaning = [u for u in collected if u["sentence"] == "Overused verbs"][0]
        self.assertIn("Heading: voicecheck", meaning["context"])
        self.assertIn("Table row: ai-tic | Overused verbs | The launch is gated on approval. / The pane gains Overview.", meaning["context"])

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

    def test_inline_hyphens_pluses_and_decimals_survive_list_stripping(self):
        text = (
            "- **Completed items are hidden** - use `--include-completed` to see them.\n"
            "- A card takes `60 + 0.62·h` ms.\n"
            "- 4.5:1 or better on the page.\n"
        )
        collected = vc.units(text)
        self.assertEqual([u["sentence"] for u in collected], [
            "Completed items are hidden - use --include-completed to see them.",
            "A card takes 60 + 0.62·h ms.",
            "4.5:1 or better on the page.",
        ])

    def test_multiline_blockquote_strips_every_continuation_marker(self):
        text = "> **Note:** termtint uses escape sequences.\n> These only work in\n> iTerm2 on macOS.\n"
        collected = vc.units(text)
        self.assertEqual([u["sentence"] for u in collected], [
            "Note: termtint uses escape sequences.",
            "These only work in iTerm2 on macOS.",
        ])

    def test_heading_without_blank_line_flushes_before_paragraph(self):
        text = "## Section\nThe renderer prints a row.\n"
        collected = vc.units(text)
        self.assertEqual([(u["line"], u["sentence"]) for u in collected], [
            (1, "Section"),
            (2, "The renderer prints a row."),
        ])
        self.assertIn("Heading: Section", collected[1]["context"])
        self.assertNotIn("The renderer prints a row.", collected[0]["sentence"])

    def test_inline_quadruple_backtick_does_not_open_fence(self):
        text = (
            "**Streaming.** Before committing a part the worker writes it as text with\n"
            "```` ```walkthrough ```` fences. The plugin tails events.\n"
        )
        collected = vc.units(text)
        self.assertEqual([u["sentence"] for u in collected], [
            "Streaming.",
            "Before committing a part the worker writes it as text with ```walkthrough fences.",
            "The plugin tails events.",
        ])
        self.assertTrue(collected[0]["check_bold_lead"])
        self.assertFalse(collected[1]["check_bold_lead"])

    def test_bold_lead_in_detection_targets_only_multi_sentence_blocks_and_merges_furniture(self):
        doc = (
            "- **Cache invalidation.** The daemon drops expired keys every hour.\n"
            "- *Retry limits.* The worker stops after six failures.\n"
            "- **Run migrations before deploying.**\n"
            "- Plain list item with two sentences. Nothing is bold here.\n"
        )
        extracted = vc.units(doc)
        flagged_candidates = [u["sentence"] for u in extracted if u["check_bold_lead"]]
        self.assertEqual(flagged_candidates, ["Cache invalidation.", "Retry limits."])

        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"answers": {}}).encode()

        def fake_urlopen(request, timeout=0):
            captured["questions"] = json.loads(request.data.decode())["questions"]
            return FakeResponse()

        with mock.patch.object(vc.urllib.request, "urlopen", side_effect=fake_urlopen):
            vc.ask(extracted[:3], "test-model", "test-key", 10.0)
        self.assertIn("b0", captured["questions"])
        self.assertNotIn("b1", captured["questions"])
        self.assertIn("b2", captured["questions"])

        merged_g, merged_f = vc._merge_targeted_answer(
            {"probabilities": {"problem": 0.15}},
            {"choice": "none"},
            {"probabilities": {"problem": 0.94}},
            "furniture",
        )
        self.assertEqual(merged_g["probabilities"]["problem"], 0.94)
        self.assertEqual(merged_f["choice"], "furniture")

    def test_nested_fences_follow_commonmark_length_and_char_rules(self):
        text = (
            "````markdown\n"
            "```python\n"
            "The page says so.\n"
            "```\n"
            "Still inside four-backtick fence.\n"
            "````\n"
            "Outside the fence.\n"
        )
        collected = vc.units(text)
        self.assertEqual([u["sentence"] for u in collected], ["Outside the fence."])

    def test_unmatched_triple_backtick_does_not_corrupt_later_code_spans(self):
        text = "- Writes with ```walkthrough fences. The server's `events` stream runs at 1/s.\n"
        collected = vc.units(text)
        self.assertEqual(collected[1]["sentence"], "The server's events stream runs at 1/s.")

    def test_bold_containing_asterisk_and_ellipsis_sentence_splitting(self):
        text = (
            "- **`signal` and the `on*` callbacks are function values.** They work only in-process.\n"
            "- Values include nested components. `\"\"\"…\"\"\"` holds multi-line text.\n"
        )
        collected = vc.units(text)
        self.assertEqual([u["sentence"] for u in collected], [
            "signal and the on* callbacks are function values.",
            "They work only in-process.",
            "Values include nested components.",
            '"""…""" holds multi-line text.',
        ])
        self.assertIn("Lead-in: bold", collected[0]["context"])
        self.assertNotIn("Lead-in: bold", collected[1]["context"])
        self.assertNotIn("Lead-in: bold", collected[2]["context"])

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
    def _load_jsonl(self, name):
        path = os.path.join(os.path.dirname(__file__), "evals", name)
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_public_corpus_and_heldout_provenance_caps_and_disjointness(self):
        corpus = self._load_jsonl("corpus.jsonl")
        heldout = self._load_jsonl("heldout.jsonl")
        fixtures = self._load_jsonl("fixtures.jsonl")
        self.assertTrue(corpus)
        self.assertTrue(heldout)
        valid_categories = set(vc.FIXES) | {"none"}

        for name, rows in (("corpus.jsonl", corpus), ("heldout.jsonl", heldout)):
            self.assertEqual({r["label"] for r in rows}, {0, 1}, name)
            by_file: dict[str, int] = {}
            block_kinds = set()
            for row in rows:
                src = row["source"]
                self.assertTrue(src.startswith("https://github.com/"), src)
                if "/blob/" in src:
                    self.assertIn("#L", src)
                else:
                    self.assertRegex(src, r"^https://github\.com/[^/]+/[^/]+/(?:pull|issues)/\d+$")
                self.assertIn(row["category"], valid_categories)
                self.assertEqual(row["category"] == "none", row["label"] == 0)
                self.assertNotRegex(json.dumps(row), r"\b(?:thr_|sess_)[A-Za-z0-9_-]{6,}")
                base = src.split("#")[0]
                by_file[base] = by_file.get(base, 0) + 1
                block_kinds.add(row.get("blockKind"))
            self.assertLessEqual(max(by_file.values()), 8, f"{name} exceeded 8 rows/file")
            self.assertTrue({"prose", "heading", "table"}.issubset(block_kinds), f"{name} missing block kinds")
            self.assertTrue(any(r["stratum"].startswith("ext-") for r in rows), f"{name} missing external stratum")

        corpus_sents = {r["sentence"].strip().lower() for r in corpus}
        heldout_sents = {r["sentence"].strip().lower() for r in heldout}
        fixture_sents = {r["sentence"].strip().lower() for r in fixtures}
        self.assertEqual(corpus_sents & heldout_sents, set())
        self.assertEqual(corpus_sents & fixture_sents, set())
        self.assertEqual(heldout_sents & fixture_sents, set())

    def test_prompt_has_no_verbatim_eval_leakage(self):
        prompt = " ".join([
            vc.DEVICES,
            vc.DECISION,
            " ".join(vc.CRITERIA.values()),
            " ".join(vc.EM_DASH_CRITERIA.values()),
        ]).lower()
        for name in ("fixtures.jsonl", "corpus.jsonl", "heldout.jsonl"):
            for row in self._load_jsonl(name):
                sentence = row["sentence"].strip().lower()
                if len(sentence.split()) >= 4:
                    self.assertNotIn(sentence, prompt, f"leaked from {name}: {row['sentence']}")

    def test_em_dash_in_code_span_is_skipped_by_units(self):
        doc = "Print `foo — bar` to stdout.\n\nThe retry finished—the queue stayed full.\n"
        parsed = vc.units(doc)
        self.assertEqual(len(parsed), 2)
        self.assertFalse(parsed[0]["check_em_dash"])
        self.assertTrue(parsed[1]["check_em_dash"])

    def test_em_dash_merge_promotes_prose_violation_without_overwriting_primary_category(self):
        g_clean = {"probabilities": {"problem": 0.15}}
        f_none = {"choice": "none"}
        e_hit = {"probabilities": {"problem": 0.96}}
        merged_g, merged_f = vc._merge_em_dash_answer(g_clean, f_none, e_hit)
        self.assertEqual(merged_g["probabilities"]["problem"], 0.96)
        self.assertEqual(merged_f["choice"], "em-dash")

        # Keep an existing high-confidence primary category on multi-defect sentences.
        g_primary = {"probabilities": {"problem": 0.88}}
        f_primary = {"choice": "missing-actor"}
        merged_g2, merged_f2 = vc._merge_em_dash_answer(g_primary, f_primary, e_hit)
        self.assertEqual(merged_g2["probabilities"]["problem"], 0.96)
        self.assertEqual(merged_f2["choice"], "missing-actor")

        # Clean em-dash evaluation leaves a clean sentence clean.
        e_clean = {"probabilities": {"problem": 0.12}}
        merged_g3, merged_f3 = vc._merge_em_dash_answer(g_clean, f_none, e_clean)
        self.assertEqual(merged_g3["probabilities"]["problem"], 0.15)
        self.assertEqual(merged_f3["choice"], "none")

    def test_ask_adds_em_dash_question_only_for_em_dash_candidates(self):
        seen_bodies = []

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"answers": {}, "providerMetadata": {"gateway": {"cost": 0}}}).encode()

        def fake_urlopen(req, timeout=60):
            seen_bodies.append(json.loads(req.data.decode()))
            return FakeResp()

        items = vc.units("Plain sentence.\n\nPrint `a — b` now.\n\nThe job failed—the lock stayed held.\n")
        with mock.patch.object(vc.urllib.request, "urlopen", side_effect=fake_urlopen):
            vc.ask(items, "example/model", "test-key", 10.0)
        questions = seen_bodies[0]["questions"]
        self.assertNotIn("e0", questions)
        self.assertNotIn("e1", questions)
        self.assertIn("e2", questions)


class EvaluatorTests(unittest.TestCase):
    def setUp(self):
        path = os.path.join(os.path.dirname(__file__), "evals", "run.py")
        self.evaluator = importlib.machinery.SourceFileLoader("voicecheck_eval", path).load_module()

    def test_custom_corpus_scores_all_rows_with_classified_only_filtering(self):
        rows = [
            {"sentence": "The page says so.", "label": 1, "category": "missing-actor"},
            {"sentence": "The compiler prints the output.", "label": 0, "category": "none"},
        ]
        answers = {
            "g0": {"probabilities": {"problem": 0.9}},
            "f0": {"choice": "missing-actor"},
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
        # Classified-only drops row 1 (cat=none) so fp=0, tp=1.
        self.assertEqual(payload["sweep"][0]["tp"], 1)
        self.assertEqual(payload["sweep"][0]["fp"], 0)
        self.assertEqual(payload["macroCategoryRecall"], 1.0)
        self.assertEqual(payload["perCategory"]["missing-actor"]["exact"], 1)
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

    def test_row_line_anchor_prevents_repeated_sentence_multiplication(self):
        source = "https://github.com/o/r/blob/abc1234/notes.md"
        document = (
            "# One\n\nObserved: version 1.\n\n"
            "# Two\n\nObserved: version 1.\n\n"
            "# Three\n\nObserved: version 1.\n"
        )
        row = {"sentence": "Observed: version 1.", "label": 1, "source": source + "#L7"}
        units, from_source = self.evaluator.tool_units(row, {source: document})
        self.assertTrue(from_source)
        self.assertEqual(len(units), 1)
        self.assertIn("Heading: Two", units[0]["context"])

    def test_row_without_source_keeps_stored_context(self):
        row = {"sentence": "The page says so.", "label": 1, "context": "heading: Notes"}
        units, from_source = self.evaluator.tool_units(row, {})
        self.assertFalse(from_source)
        self.assertEqual(units[0]["context"], "heading: Notes")

    def test_empty_corpus_fails_cleanly(self):
        with tempfile.NamedTemporaryFile() as f, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.evaluator.main(["--corpus", f.name]), 2)


class WritingEvalTests(unittest.TestCase):
    def setUp(self):
        path = os.path.join(os.path.dirname(__file__), "evals", "writing_eval.py")
        self.writing_eval = importlib.machinery.SourceFileLoader("voicecheck_writing_eval", path).load_module()

    def test_build_pi_command_isolates_session_and_loads_target_skill(self):
        cmd = self.writing_eval.build_pi_command(
            model="vercel-ai-gateway/google/gemini-4-neon",
            tools="read",
            skill_dir="/tmp/agent-voice",
            thinking="high",
        )
        for flag in (
            "--no-session",
            "--no-extensions",
            "--no-mcp",
            "--no-skills",
            "--no-prompt-templates",
            "--no-themes",
            "--no-context-files",
        ):
            self.assertIn(flag, cmd)
        self.assertIn("--thinking", cmd)
        self.assertEqual(cmd[cmd.index("--thinking") + 1], "high")
        self.assertEqual(cmd[cmd.index("--skill") + 1], "/tmp/agent-voice")

    def test_parse_pi_json_stream_tracks_skill_reads_voicecheck_and_cost(self):
        events = [
            {"type": "turn_start"},
            {
                "type": "agent_end",
                "messages": [
                    {
                        "role": "assistant",
                        "model": "anthropic/claude-sonnet-5.5",
                        "thinkingLevel": "medium",
                        "usage": {"input": 100, "output": 50, "cost": {"total": 0.0123}},
                        "content": [
                            {"type": "toolCall", "name": "read", "arguments": {"path": "/repo/skills/agent-voice/SKILL.md"}},
                            {"type": "toolCall", "name": "bash", "arguments": {"command": "/repo/skills/agent-voice/scripts/voicecheck draft.md"}},
                            {"type": "text", "text": "Wrote draft.md (820 words)."},
                        ],
                    }
                ],
            },
        ]
        parsed = self.writing_eval.parse_pi_json_stream("\n".join(json.dumps(e) for e in events))
        self.assertEqual(parsed["finalText"], "Wrote draft.md (820 words).")
        self.assertEqual(parsed["turns"], 1)
        self.assertEqual(parsed["toolCalls"], 2)
        self.assertEqual(parsed["skillReads"], 1)
        self.assertEqual(parsed["voicecheckRuns"], 1)
        self.assertEqual(parsed["costUsd"], 0.0123)
        self.assertEqual(parsed["model"], "anthropic/claude-sonnet-5.5")
        self.assertEqual(parsed["thinkingLevel"], "medium")

    def test_extract_and_validate_grade_handles_fenced_json_and_rejects_bad_scores(self):
        raw = 'Here is the grade:\n```json\n' + json.dumps({
            "overall_score": 8,
            "verdict": "pass",
            "dimensions": {
                "voice_and_naturalness": 4,
                "concrete_subjects_and_actors": 5,
                "writer_invisibility": 4,
                "structure_and_signal": 4,
                "substance_fidelity": 5,
            },
            "summary": "Clear engineering prose with concrete actors.",
            "anti_gaming_assessment": "Reads naturally without clipped rule-book tone.",
            "strengths": [{"quote": "The worker claims rows.", "reason": "Names the actor."}],
            "issues": [],
        }) + "\n```"
        grade = self.writing_eval.validate_grade(self.writing_eval.extract_json_object(raw))
        self.assertEqual(grade["overall_score"], 8)
        self.assertEqual(grade["verdict"], "pass")

        bad = dict(grade, overall_score=11)
        with self.assertRaises(ValueError):
            self.writing_eval.validate_grade(bad)

    def test_main_runs_writer_voicecheck_and_grader_and_enforces_pass_threshold(self):
        grade_payload = {
            "overall_score": 8,
            "verdict": "pass",
            "dimensions": {
                "voice_and_naturalness": 4,
                "concrete_subjects_and_actors": 4,
                "writer_invisibility": 5,
                "structure_and_signal": 4,
                "substance_fidelity": 5,
            },
            "summary": "Natural prose that names every actor and limit.",
            "anti_gaming_assessment": "Sounds like an engineer speaking directly.",
            "strengths": [{"quote": "The worker claims rows.", "reason": "Direct subject."}],
            "issues": [],
        }

        with tempfile.TemporaryDirectory() as tmp:
            draft_path = os.path.join(tmp, "draft.md")

            def fake_run_pi(cmd, *, prompt, cwd, timeout):
                self.assertTrue(prompt)
                if "--skill" in cmd:
                    with open(draft_path, "w", encoding="utf-8") as f:
                        f.write(" ".join(["word"] * 600) + "\n")
                    return {
                        "finalText": "done",
                        "turns": 3,
                        "toolCalls": 4,
                        "skillReads": 1,
                        "voicecheckRuns": 1,
                        "inputTokens": 500,
                        "outputTokens": 300,
                        "costUsd": 0.02,
                        "model": "anthropic/claude-sonnet-5.5",
                        "thinkingLevel": None,
                        "elapsedMs": 1200,
                    }, 0, ""
                return {
                    "finalText": json.dumps(grade_payload),
                    "turns": 1,
                    "toolCalls": 3,
                    "skillReads": 1,
                    "voicecheckRuns": 0,
                    "inputTokens": 700,
                    "outputTokens": 200,
                    "costUsd": 0.01,
                    "model": "google/gemini-4-neon",
                    "thinkingLevel": "high",
                    "elapsedMs": 900,
                }, 0, ""

            out = io.StringIO()
            with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
                 mock.patch.object(self.writing_eval.shutil, "which", return_value="/usr/local/bin/pi"), \
                 mock.patch.object(self.writing_eval, "run_pi_agent", side_effect=fake_run_pi), \
                 mock.patch.object(
                     self.writing_eval,
                     "run_voicecheck_json",
                     return_value={"ok": True, "checked": 25, "scored": 25, "items": []},
                 ), \
                 contextlib.redirect_stdout(out):
                code = self.writing_eval.main(["--out-dir", tmp, "--min-words", "500", "--pass-score", "7", "--json"])
            self.assertEqual(code, 0)
            report = json.loads(out.getvalue())
            self.assertTrue(report["passed"])
            self.assertEqual(report["wordCount"], 600)
            self.assertEqual(report["grade"]["overall_score"], 8)
            self.assertTrue(os.path.exists(os.path.join(tmp, "report.json")))

            # Failing threshold returns exit 1
            out2 = io.StringIO()
            with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
                 mock.patch.object(self.writing_eval.shutil, "which", return_value="/usr/local/bin/pi"), \
                 mock.patch.object(self.writing_eval, "run_pi_agent", side_effect=fake_run_pi), \
                 mock.patch.object(
                     self.writing_eval,
                     "run_voicecheck_json",
                     return_value={"ok": True, "checked": 25, "scored": 25, "items": []},
                 ), \
                 contextlib.redirect_stdout(out2):
                code2 = self.writing_eval.main(["--out-dir", tmp, "--pass-score", "9", "--json"])
            self.assertEqual(code2, 1)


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
        self.assertIn("neighboring sentences in the context", body["questions"]["f0"]["instructions"])

    def test_default_threshold_boundary(self):
        self.assertEqual(vc.DEFAULT_THRESHOLD, 0.60)
        text = "First sentence.\n\nSecond sentence.\n"

        def answer(items, model, key, timeout):
            return {
                "g0": {"probabilities": {"problem": 0.59}},
                "f0": {"choice": "missing-actor"},
                "g1": {"probabilities": {"problem": 0.60}},
                "f1": {"choice": "missing-actor"},
            }, 0.0

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 1)
        self.assertEqual(err, "")
        self.assertEqual([item["sentence"] for item in output["items"]], ["Second sentence."])

    def run_cli(self, text, args, ask):
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=ask), \
             mock.patch.object(vc, "check_editorial", return_value=([], 0.0, None)), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = vc.main(["voicecheck", "--json", *args])
        return result, json.loads(out.getvalue()), err.getvalue()

    def test_editorial_pass_parses_validates_and_respects_no_editorial(self):
        doc = "\n".join(f"Sentence {i} explains a concrete detail." for i in range(15)) + "\n"
        editorial_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "items": [
                            {
                                "line": 3,
                                "category": "count-lead-in",
                                "quote": "Sentence 2 explains a concrete detail.",
                                "hint": "Drop the count before the table.",
                            },
                            {
                                "line": 999,
                                "category": "count-lead-in",
                                "quote": "Out of range line should be ignored.",
                                "hint": "Ignore.",
                            },
                            {
                                "line": 4,
                                "category": "unknown-cat",
                                "quote": "Invalid category should be ignored.",
                                "hint": "Ignore.",
                            },
                        ]
                    })
                }
            }],
            "providerMetadata": {"gateway": {"cost": 0.002}},
        }
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(editorial_payload).encode()
        with mock.patch.object(vc.urllib.request, "urlopen", return_value=response):
            found, cost, err = vc.check_editorial([("doc.md", doc)], "openai/gpt-6-luna", "test-key", 10.0)
        self.assertIsNone(err)
        self.assertEqual(cost, 0.002)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["category"], "editorial:count-lead-in")
        self.assertEqual(found[0]["scope"], "document")
        self.assertEqual(found[0]["line"], 3)

        def clean_ask(items, model, key, timeout):
            out = {}
            for i in range(len(items)):
                out[f"g{i}"] = {"probabilities": {"problem": 0.05}}
                out[f"f{i}"] = {"choice": "none"}
            return out, 0.001

        out_ed = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=clean_ask), \
             mock.patch.object(vc, "check_editorial", return_value=(found, 0.002, None)) as ed_mock, \
             mock.patch.object(vc.sys, "stdin", io.StringIO(doc)), \
             contextlib.redirect_stdout(out_ed):
            rc = vc.main(["voicecheck", "--json"])
        self.assertEqual(rc, 1)
        ed_mock.assert_called_once()
        data = json.loads(out_ed.getvalue())
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["scope"], "document")
        self.assertEqual(data["items"][0]["hint"], "Drop the count before the table.")

        out_no_ed = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=clean_ask), \
             mock.patch.object(vc, "check_editorial", return_value=(found, 0.002, None)) as ed_mock2, \
             mock.patch.object(vc.sys, "stdin", io.StringIO(doc)), \
             contextlib.redirect_stdout(out_no_ed):
            rc2 = vc.main(["voicecheck", "--no-editorial", "--json"])
        self.assertEqual(rc2, 0)
        ed_mock2.assert_not_called()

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
        text = "A control shows only while active, and a hidden control keeps its value.\n\nThe loop waits two seconds.\n"

        def answer(items, model, key, timeout):
            self.assertEqual(len(items), 2)
            return {
                "g0": {"probabilities": {"problem": 0.92}},
                "f0": {"choice": "cadence"},
                "g1": {"probabilities": {"problem": 0.12}},
                "f1": {"choice": "none"},
            }, 0.001

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 1)
        self.assertEqual(err, "")
        self.assertFalse(output["ok"])
        self.assertTrue(output["complete"])
        self.assertEqual(output["files"], ["<stdin>"])
        self.assertEqual(output["checked"], 2)
        self.assertEqual(output["scored"], 2)
        self.assertEqual(len(output["items"]), 1)
        self.assertEqual(output["items"][0]["file"], "<stdin>")
        self.assertEqual(output["items"][0]["line"], 1)
        self.assertEqual(output["items"][0]["category"], "cadence")
        self.assertEqual(output["items"][0]["confidence"], 0.92)
        self.assertEqual(output["items"][0]["hint"], vc.FIXES["cadence"])
        self.assertEqual(output["items"][0]["sentence"], "A control shows only while active, and a hidden control keeps its value.")
        self.assertIn("model", output["meta"])
        self.assertIn("elapsedMs", output["meta"])
        self.assertIn("costUsd", output["meta"])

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
        self.assertTrue(output["ok"])
        self.assertTrue(output["complete"])
        self.assertEqual(output["items"], [])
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
                out[f"f{i}"] = {"choice": "missing-actor" if flag else "none"}
            return out, 0.0

        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(vc.main(["voicecheck", "--selftest", "--model", "example/model"]), 0)
        self.assertEqual(seen_total, len(cases))

    def test_selftest_fails_when_clean_fixture_is_flagged(self):
        def flag_everything(items, model, key, timeout):
            out = {}
            for i in range(len(items)):
                out[f"g{i}"] = {"probabilities": {"problem": 0.95}}
                out[f"f{i}"] = {"choice": "missing-actor"}
            return out, 0.0

        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key"}), \
             mock.patch.object(vc, "ask", side_effect=flag_everything), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(vc.main(["voicecheck", "--selftest", "--model", "example/model"]), 1)

    def test_failed_request_exits_two_and_reports_zero_scored(self):
        result, output, err = self.run_cli(
            "The interface carries a label.", [], urllib.error.URLError("offline")
        )
        self.assertEqual(result, 2)
        self.assertFalse(output["ok"])
        self.assertFalse(output["complete"])
        self.assertEqual(output["items"], [])
        self.assertEqual(output["checked"], 1)
        self.assertEqual(output["scored"], 0)
        self.assertIn("1 of 1 batch failed", err)

    def test_missing_or_invalid_score_exits_two(self):
        answers = {"g0": {"probabilities": {"problem": 0.1}}, "f0": {"choice": "none"}}
        result, output, err = self.run_cli(
            "First sentence.\n\nSecond sentence.", [], [(answers, 0.0)]
        )
        self.assertEqual(result, 2)
        self.assertFalse(output["complete"])
        self.assertEqual(output["checked"], 2)
        self.assertEqual(output["scored"], 1)
        self.assertIn("omitted scores", err)

        answers2 = {"g0": {"probabilities": {"problem": False}}, "f0": {"choice": "missing-actor"}}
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
                out[f"f{i}"] = {"choice": "missing-actor"}
            return out, 0.001

        result, output, err = self.run_cli(text, [], answer)
        self.assertEqual(result, 1)
        self.assertEqual(sorted(batch_sizes), [6, 24])
        self.assertEqual(output["checked"], 30)
        self.assertEqual(output["scored"], 30)
        self.assertEqual(len(output["items"]), 30)
        self.assertEqual(err, "")

    def test_text_report_human_vs_agent_and_verbose(self):
        text = "Sentence 0 carries a label.\n\nSentence 1 stays local.\n"

        def answer(items, model, key, timeout):
            return {
                "g0": {"probabilities": {"problem": 0.85}},
                "f0": {"choice": "ai-tic"},
                "g1": {"probabilities": {"problem": 0.95}},
                "f1": {"choice": "state-verb"},
            }, 0.00042

        # Human default (AI_AGENT=0): 3 lines per item with hints, compact duration/cost in summary, no model ID
        out_human = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key", "AI_AGENT": "0"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out_human), contextlib.redirect_stderr(io.StringIO()):
            result = vc.main(["voicecheck"])
        self.assertEqual(result, 1)
        human_text = out_human.getvalue()
        self.assertIn("line 3  state-verb  0.95", human_text)
        self.assertIn(vc.FIXES["state-verb"], human_text)
        self.assertRegex(human_text, r"2 flagged \(2 sentences, \d+ms, \$0\.0004\)")
        self.assertNotIn("finding", human_text)
        self.assertNotIn(vc.DEFAULT_MODEL, human_text)
        self.assertLess(human_text.index("line 3"), human_text.index("line 1"))

        # Agent default (AI_AGENT=1): omits hints and model ID, keeps compact duration/cost
        out_agent = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key", "AI_AGENT": "1"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out_agent), contextlib.redirect_stderr(io.StringIO()):
            result2 = vc.main(["voicecheck"])
        self.assertEqual(result2, 1)
        agent_text = out_agent.getvalue()
        self.assertIn("line 3  state-verb  0.95", agent_text)
        self.assertNotIn(vc.FIXES["state-verb"], agent_text)
        self.assertRegex(agent_text, r"2 flagged \(2 sentences, \d+ms, \$0\.0004\)")
        self.assertNotIn(vc.DEFAULT_MODEL, agent_text)

        # Agent + --verbose + --sort line: includes hints, model ID, and line order
        out_verbose = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key", "AI_AGENT": "1"}), \
             mock.patch.object(vc, "ask", side_effect=answer), \
             mock.patch.object(vc.sys, "stdin", io.StringIO(text)), \
             contextlib.redirect_stdout(out_verbose), contextlib.redirect_stderr(io.StringIO()):
            result3 = vc.main(["voicecheck", "-v", "--sort", "line"])
        self.assertEqual(result3, 1)
        verbose_text = out_verbose.getvalue()
        self.assertIn(vc.FIXES["state-verb"], verbose_text)
        self.assertIn(vc.DEFAULT_MODEL, verbose_text)
        self.assertLess(verbose_text.index("line 1"), verbose_text.index("line 3"))

    def test_summary_formatting_for_duration_cost_incomplete_and_model_override(self):
        self.assertEqual(vc._format_duration(357), "357ms")
        self.assertEqual(vc._format_duration(1420), "1.4s")
        self.assertEqual(vc._format_duration(18400), "18.4s")
        self.assertEqual(vc._format_cost(0.0), "$0.0000")
        self.assertEqual(vc._format_cost(0.00004), "<$0.0001")
        self.assertEqual(vc._format_cost(0.00642), "$0.0064")

        # Clean scoped summary
        out_clean = io.StringIO()
        with contextlib.redirect_stdout(out_clean):
            vc.report(
                [],
                as_json=False,
                elapsed_ms=410,
                cost=0.0007,
                checked=12,
                scored=12,
                model=vc.DEFAULT_MODEL,
                files=["doc.md"],
                line_ranges=[(120, 160)],
                color=False,
            )
        self.assertEqual(out_clean.getvalue().strip(), "clean (12 sentences, lines 120-160, 410ms, $0.0007)")

        # Incomplete summary with >1s duration and overridden model
        out_inc = io.StringIO()
        with contextlib.redirect_stdout(out_inc):
            vc.report(
                [{"file": "doc.md", "line": 4, "sentence": "The launch is gated.", "category": "ai-tic", "confidence": 0.95}],
                as_json=False,
                elapsed_ms=18400,
                cost=0.0041,
                checked=64,
                scored=40,
                model="custom/model",
                files=["doc.md"],
                agent_env=True,
                color=False,
            )
        self.assertIn("1 flagged (40/64 sentences, incomplete, 18.4s, $0.0041, custom/model)", out_inc.getvalue())

    def test_is_agent_env_precedence_and_opt_out(self):
        self.assertFalse(vc.is_agent_env({}))
        self.assertTrue(vc.is_agent_env({"PI_CODING_AGENT": "1"}))
        self.assertTrue(vc.is_agent_env({"CLAUDECODE": "1"}))
        self.assertTrue(vc.is_agent_env({"CODEX_THREAD_ID": "abc"}))
        self.assertTrue(vc.is_agent_env({"AI_AGENT": "1"}))
        self.assertTrue(vc.is_agent_env({"AGENT": "true"}))
        # Explicit opt-out overrides coding-agent vars
        self.assertFalse(vc.is_agent_env({"AI_AGENT": "0", "PI_CODING_AGENT": "1"}))
        self.assertFalse(vc.is_agent_env({"AGENT": "false", "CLAUDE_CODE": "1"}))

    def test_multi_file_parses_independently_with_path_line_locations(self):
        with tempfile.TemporaryDirectory() as tmp:
            p1 = os.path.join(tmp, "a.md")
            p2 = os.path.join(tmp, "b.md")
            with open(p1, "w", encoding="utf-8") as f:
                f.write("# Alpha\n\nThe core stays on loopback.\n")
            with open(p2, "w", encoding="utf-8") as f:
                f.write("The launch is gated on approval.\n")

            seen_contexts = {}

            def answer(items, model, key, timeout):
                out = {}
                for i, item in enumerate(items):
                    seen_contexts[(item["file"], item["line"])] = item["context"]
                    if "stays on loopback" in item["sentence"]:
                        out[f"g{i}"] = {"probabilities": {"problem": 0.90}}
                        out[f"f{i}"] = {"choice": "state-verb"}
                    elif "gated on approval" in item["sentence"]:
                        out[f"g{i}"] = {"probabilities": {"problem": 0.96}}
                        out[f"f{i}"] = {"choice": "ai-tic"}
                    else:
                        out[f"g{i}"] = {"probabilities": {"problem": 0.05}}
                        out[f"f{i}"] = {"choice": "none"}
                return out, 0.0

            out_txt = io.StringIO()
            with mock.patch.dict(os.environ, {"AI_GATEWAY_API_KEY": "test-key", "AI_AGENT": "1"}), \
                 mock.patch.object(vc, "ask", side_effect=answer), \
                 contextlib.redirect_stdout(out_txt), contextlib.redirect_stderr(io.StringIO()):
                code = vc.main(["voicecheck", p1, p2])
            self.assertEqual(code, 1)
            text = out_txt.getvalue()
            self.assertIn(f"{p2}:1  ai-tic  0.96", text)
            self.assertIn(f"{p1}:3  state-verb  0.90", text)
            self.assertRegex(text, r"2 flagged \(3 sentences, 2 files, \d+ms, \$0\.0000\)")
            # File 2 did not inherit Heading: Alpha from File 1
            self.assertIn("Heading: Alpha", seen_contexts[(p1, 3)])
            self.assertNotIn("Heading: Alpha", seen_contexts[(p2, 1)])

    def test_tty_ansi_styling_and_no_color(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        fake_tty = FakeTTY()
        self.assertTrue(vc.use_color(as_json=False, stream=fake_tty, env={}))
        self.assertFalse(vc.use_color(as_json=False, stream=fake_tty, env={"NO_COLOR": "1"}))
        self.assertFalse(vc.use_color(as_json=True, stream=fake_tty, env={}))
        self.assertFalse(vc.use_color(as_json=False, stream=io.StringIO(), env={}))

        out_styled = io.StringIO()
        with contextlib.redirect_stdout(out_styled):
            vc.report(
                [{"file": "doc.md", "line": 4, "sentence": "The launch is gated.", "category": "ai-tic", "confidence": 0.95}],
                as_json=False,
                elapsed_ms=100,
                cost=0.001,
                checked=1,
                scored=1,
                model=vc.DEFAULT_MODEL,
                files=["doc.md"],
                agent_env=False,
                color=True,
            )
        self.assertIn("\x1b[1mdoc.md:4\x1b[0m", out_styled.getvalue())
        self.assertIn("\x1b[33mai-tic\x1b[0m", out_styled.getvalue())

        out_plain = io.StringIO()
        with contextlib.redirect_stdout(out_plain):
            vc.report(
                [{"file": "doc.md", "line": 4, "sentence": "The launch is gated.", "category": "ai-tic", "confidence": 0.95}],
                as_json=False,
                elapsed_ms=100,
                cost=0.001,
                checked=1,
                scored=1,
                model=vc.DEFAULT_MODEL,
                files=["doc.md"],
                agent_env=False,
                color=False,
            )
        self.assertNotIn("\x1b[", out_plain.getvalue())

    def test_lines_flag_sends_only_in_range_sentences_with_context(self):
        text = "# Heading\n\nFirst sentence.\n\nSecond sentence.\n\nThird sentence.\n"
        calls = []

        def answer(items, model, key, timeout):
            calls.append([(item["line"], item["sentence"], item["context"]) for item in items])
            return {
                f"g{i}": {"probabilities": {"problem": 0.85}} for i in range(len(items))
            } | {
                f"f{i}": {"choice": "furniture"} for i in range(len(items))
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
