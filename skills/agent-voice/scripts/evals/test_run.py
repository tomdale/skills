"""Unit tests for the pure scoring functions in run.py. No network or model."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import run  # noqa: E402
import priors  # noqa: E402


def row(source, kind="readme", label=0, matched=(), score=0.0, candidate=None):
    return {"source": source, "kind": kind, "label": label, "matched": list(matched),
            "score": score, "candidate": bool(matched) if candidate is None else candidate,
            "sentence": "s"}


class SplitTests(unittest.TestCase):
    def corpus(self):
        rows = []
        for kind in ("readme", "design"):
            for f in range(10):
                rows += [row(f"https://x/{kind}{f}.md#L{i}", kind) for i in range(1 + f % 4)]
        return rows

    def test_files_stay_whole_and_deterministic(self):
        rows = self.corpus()
        a, b = run.make_split(rows), run.make_split(rows)
        self.assertEqual(a, b)
        train, test = run.apply_split(rows, a)
        self.assertEqual(len(train) + len(test), len(rows))
        self.assertFalse({run.source_file(r) for r in train} & {run.source_file(r) for r in test})

    def test_stratified_and_balanced(self):
        rows = self.corpus()
        train, test = run.apply_split(rows, run.make_split(rows))
        for kind in ("readme", "design"):
            n = sum(1 for r in train if r["kind"] == kind)
            m = sum(1 for r in test if r["kind"] == kind)
            self.assertGreater(n, 0)
            self.assertGreater(m, 0)
            self.assertLessEqual(abs(n - m), 4)

    def test_missing_file_is_an_error(self):
        with self.assertRaises(ValueError):
            run.apply_split([row("https://x/new.md")], {"files": {}})

    def test_load_split_reuses_stored_file(self):
        import tempfile
        rows = self.corpus()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "split.json")
            first = run.load_split(rows, p)
            self.assertEqual(run.load_split(list(reversed(rows)), p), first)


class MetricTests(unittest.TestCase):
    def test_prf(self):
        m = run.prf([True, True, False, False], [True, False, True, False])
        self.assertEqual((m["tp"], m["fp"], m["fn"]), (1, 1, 1))
        self.assertAlmostEqual(m["f1"], 0.5)

    def test_prf_empty(self):
        self.assertEqual(run.prf([False], [False])["f1"], 0.0)

    def test_pattern_precision_ignores_non_candidates(self):
        train = [row("a", label=1, matched=["p"]), row("b", label=0, matched=["p"]),
                 row("c", label=0, matched=["q"]), row("d", label=1, matched=["p"], candidate=False)]
        self.assertEqual(run.pattern_precision(train), {"p": 0.5, "q": 0.0})

    def test_pattern_rule(self):
        rows = [row("a", matched=["p"]), row("b", matched=["q"]), row("c", matched=["new"]), row("d")]
        self.assertEqual(run.predict_pattern_rule(rows, {"p": 0.5, "q": 0.49}), [True, False, False, False])

    def test_model_prediction_needs_candidate(self):
        rows = [row("a", matched=["p"], score=0.9), row("b", score=0.9), row("c", matched=["p"], score=0.4)]
        self.assertEqual(run.predict_model(rows, 0.5), [True, False, False])

    def test_blend_score(self):
        r = row("a", matched=["p", "q"], score=0.8)
        self.assertAlmostEqual(run.blend_score(r, {"p": 0.2, "q": 0.6}, 0.3, 0.5), 0.7)
        self.assertAlmostEqual(run.blend_score(r, {}, 0.3, 0.5), 0.55)

    def test_fit_blend_uses_train_signal(self):
        train = [row(str(i), label=1, matched=["good"], score=0.6) for i in range(5)]
        train += [row(f"n{i}", label=0, matched=["bad"], score=0.6) for i in range(5)]
        prec = run.pattern_precision(train)
        w, t = run.fit_blend(train, prec, run.candidate_base_rate(train))
        pred = run.predict_blend(train, prec, 0.5, w, t)
        self.assertEqual(pred, [True] * 5 + [False] * 5)

    def test_bootstrap_deterministic_and_ordered(self):
        actual = [True, False] * 20
        a = list(actual)
        b = [True] * 40
        r1 = run.paired_bootstrap(a, b, actual, rounds=200)
        self.assertEqual(r1, run.paired_bootstrap(a, b, actual, rounds=200))
        point, lo, hi = r1
        self.assertLessEqual(lo, point)
        self.assertLessEqual(point, hi)
        self.assertGreater(point, 0)

    def test_bootstrap_identical_methods(self):
        actual = [True, False, True, False]
        self.assertEqual(run.paired_bootstrap(actual, actual, actual, rounds=50), (0.0, 0.0, 0.0))

    def test_pattern_table(self):
        rows = [row("a", label=1, matched=["p"], score=0.9), row("b", label=0, matched=["p"], score=0.9),
                row("c", label=1, matched=["p"], score=0.1)]
        t = run.pattern_table(rows, {"p": 0.5}, 0.5)["p"]
        self.assertEqual((t["hits"], t["violations"], t["model_tp"], t["model_fp"]), (3, 2, 1, 1))


class PriorTests(unittest.TestCase):
    def train(self):
        # six candidates, three violations: base rate 0.5
        return ([row(f"a{i}", label=1, matched=["good"]) for i in range(2)]
                + [row("b", label=0, matched=["bad"]), row("c", label=0, matched=["bad"]), row("d", label=0, matched=["bad"])]
                + [row("e", label=1, matched=["good", "bad"]), row("f", label=1, matched=["good"], candidate=False)])

    def test_smoothing_pulls_toward_base_rate(self):
        p = priors.smoothed_priors(self.train(), ["good", "bad", "unseen"], strength=2)
        self.assertAlmostEqual(priors.candidate_base_rate(self.train()), 0.5)
        # good: 3 hits, 3 violations; bad: 4 hits, 1 violation; base 0.4
        self.assertAlmostEqual(p["good"], (3 + 2 * 0.5) / 5)
        self.assertAlmostEqual(p["bad"], (1 + 2 * 0.5) / 6)

    def test_unseen_pattern_is_base_rate(self):
        p = priors.smoothed_priors(self.train(), ["unseen"])
        self.assertAlmostEqual(p["unseen"], priors.candidate_base_rate(self.train()))

    def test_strength_zero_is_raw_precision(self):
        p = priors.smoothed_priors(self.train(), ["good", "bad"], strength=0)
        self.assertAlmostEqual(p["good"], 1.0)
        self.assertAlmostEqual(p["bad"], 0.25)

    def test_many_hits_approach_raw_precision(self):
        rows = [row(f"x{i}", label=int(i % 2 == 0), matched=["p"]) for i in range(1000)]
        self.assertAlmostEqual(priors.smoothed_priors(rows, ["p"])["p"], 0.5, places=2)

    def test_average_precision(self):
        self.assertAlmostEqual(priors.average_precision([0.9, 0.8, 0.1], [True, False, True]), (1 + 2 / 3) / 2)
        self.assertEqual(priors.average_precision([0.5], [False]), 0.0)
        self.assertAlmostEqual(priors.average_precision([0.1, 0.9], [True, False]), 0.5)

    def test_fit_rank_weight_prefers_informative_prior(self):
        # The model score points the wrong way; the pattern separates the labels.
        rows = []
        for f in range(6):
            rows.append(row(f"u{f}.md#1", label=1, matched=["good"], score=0.1))
            rows.append(row(f"u{f}.md#2", label=0, matched=["bad"], score=0.9))
        self.assertLess(priors.fit_rank_weight(rows, ["good", "bad"]), 0.5)

    def test_replace_block_and_render(self):
        block = priors.render({"p": 0.256}, 0.53, 0.4)
        self.assertIn('"p": 0.26,', block)
        out = priors.replace_block(f"a\n{priors.BEGIN} old\nx\n{priors.END}\nb", block)
        self.assertTrue(out.startswith("a\n" + priors.BEGIN) and out.endswith(priors.END + "\nb"))
        with self.assertRaises(ValueError):
            priors.replace_block("nothing", block)

    def test_old_and_new_ranking_keys(self):
        r = row("a", matched=["vibe word", "rather than"], score=0.8)
        self.assertAlmostEqual(run.old_rank_key(r), 0.8 * 0.78)
        self.assertAlmostEqual(run.old_rank_key(row("b", matched=["other"], score=0.8)), 0.4)


if __name__ == "__main__":
    unittest.main()
