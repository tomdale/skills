#!/usr/bin/env python3
"""Score voicecheck against labeled public Markdown corpora.

The development corpus (`corpus.jsonl`) holds single sentences sampled from
public Markdown documents across personal and external open-source repositories,
capped at eight rows per file and labeled against `SKILL.md` (with category and
block-kind tags). `heldout.jsonl` is a frozen, file-disjoint test split reserved
for final generalization checks.

Every sentence reaches the decision model with the same targeted-check flags
(`check_em_dash`, `check_bold_lead`) that production `voicecheck` builds. Each
row's source URL pins a file at a commit and `#L<line>` anchor. The evaluator
downloads that file once into ~/.cache/voicecheck/corpus-sources and sends the
model the exact unit and context voicecheck itself would build from it.

    ./run.py                                  # sweep thresholds on dev corpus
    ./run.py --heldout                        # evaluate held-out at shipped threshold
    ./run.py --threshold 0.60 --save-baseline /tmp/dev-base.json
    ./run.py --compare /tmp/dev-base.json --max-drop 0.02
    ./run.py --repeats 3 --json               # measure repeat flip rate & score std
"""

from __future__ import annotations

import argparse
from importlib.machinery import SourceFileLoader
import json
import math
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "voicecheck")
vc = SourceFileLoader("voicecheck_tool", TOOL).load_module()

SWEEP = (0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8)
BOOTSTRAP_RESAMPLES = 1000
BOOTSTRAP_SEED = 20261218

RAW = re.compile(r"https://github\.com/([^/]+)/([^/]+)/blob/([0-9a-f]{7,40})/([^#]+)")
LINE_ANCHOR = re.compile(r"#L(\d+)(?:-L?(\d+))?$")


def cache_dir() -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "voicecheck", "corpus-sources")


def fetch_source(source: str) -> str | None:
    """The document a row came from, at the commit its URL pins, or None.

    A pinned file never changes, so a cached copy is reused without checking.
    """
    match = RAW.match(source or "")
    if not match:
        return None
    owner, repo, sha, quoted = match.groups()
    path = urllib.parse.unquote(quoted)
    cached = os.path.join(cache_dir(), owner, repo, sha, path)
    if os.path.exists(cached):
        with open(cached, encoding="utf-8") as f:
            return f.read()
    url = f"https://raw.githubusercontent.com/{owner}/{repo}/{sha}/{urllib.parse.quote(path)}"
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            text = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, UnicodeDecodeError):
        return None
    os.makedirs(os.path.dirname(cached), exist_ok=True)
    with open(cached, "w", encoding="utf-8") as f:
        f.write(text)
    return text


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", vc.plain(text)).strip().lower()


def _source_line_range(source: str) -> tuple[int, int] | None:
    match = LINE_ANCHOR.search(source or "")
    if not match:
        return None
    lo = int(match.group(1))
    hi = int(match.group(2)) if match.group(2) else lo
    return lo, hi


def _row_key(row: dict) -> str:
    source = row.get("source") or ""
    sentence = row.get("sentence") or ""
    return f"{source}\t{sentence}" if source else sentence


def tool_units(row: dict, documents: dict[str, str]) -> tuple[list[dict], bool]:
    """The sentences voicecheck would score for this row, with raw block and context.

    When row['source'] carries a #L<line> anchor, matching is restricted to
    Markdown blocks overlapping that line so repeated lines elsewhere in the
    file cannot multiply scoring units. A row whose source cannot be loaded, or
    whose text is not found at its anchor, falls back to its stored context,
    and the second value reports which happened.
    """
    source = row.get("source", "")
    text = documents.get(source.split("#")[0])
    if text is not None:
        wanted = _norm(row["sentence"])
        anchor = _source_line_range(source)
        candidates = []
        for start, sentence, block, context, _ in vc.contextual_units(text):
            end = start + block.count("\n")
            if anchor is not None and not (end >= anchor[0] and start <= anchor[1]):
                continue
            candidates.append((start, sentence, block, context))
        exact = [
            {"sentence": sentence, "context": context, "block": block}
            for _, sentence, block, context in candidates
            if _norm(sentence) == wanted
        ]
        if exact:
            return exact[:1], True
        grouped: dict[tuple[int, str], list[dict]] = {}
        for start, sentence, block, context in candidates:
            ns = _norm(sentence)
            if ns and ns in wanted and (anchor is not None or wanted[:60] in _norm(block)):
                grouped.setdefault((start, block), []).append(
                    {"sentence": sentence, "context": context, "block": block}
                )
        for (_, block), block_units in grouped.items():
            joined = " ".join(_norm(u["sentence"]) for u in block_units)
            if joined == wanted or wanted[:60] in _norm(block):
                return block_units, True
    return [
        {
            "sentence": row["sentence"],
            "context": row.get("context", ""),
            "block": row.get("block"),
        }
    ], False


def score_corpus(
    rows: list[dict],
    key: str,
    stored_context: bool = False,
    *,
    model: str | None = None,
    return_cost: bool = False,
):
    documents: dict[str, str] = {}
    if not stored_context:
        for source in {r.get("source", "").split("#")[0] for r in rows}:
            text = fetch_source(source)
            if text is not None:
                documents[source] = text
    expanded = [tool_units(row, documents) for row in rows]
    items = [
        vc.make_eval_item(
            unit["sentence"],
            unit["context"],
            block=unit.get("block"),
            offset=i,
            line=i + 1,
        )
        for i, unit in enumerate(u for units, _ in expanded for u in units)
    ]
    answers, cost, errors = vc.score_items(items, model or vc.DEFAULT_MODEL, key, timeout=90)
    if errors:
        raise RuntimeError(f"scoring failed: {errors[0]}")
    scores = []
    for index in range(len(items)):
        answer = answers.get(f"g{index}") or {}
        score = (answer.get("probabilities") or {}).get("problem", 0.0)
        family = (answers.get(f"f{index}") or {}).get("choice") or "none"
        scores.append((score, family))
    scored = []
    position = 0
    for row, (units, from_source) in zip(rows, expanded):
        unit_scores = scores[position : position + len(units)]
        position += len(units)
        classified = [s for s in unit_scores if s[1] in vc.FIXES]
        best_classified = max(classified, key=lambda s: s[0]) if classified else (0.0, "none")
        best_raw = max(unit_scores, key=lambda s: s[0])
        scored.append({
            **row,
            "score": best_classified[0],
            "family": best_classified[1],
            "classified": bool(classified),
            "rawScore": best_raw[0],
            "rawFamily": best_raw[1],
            "fromSource": from_source,
        })
    if return_cost:
        return scored, cost
    return scored


def is_predicted(row: dict, threshold: float, *, classified_only: bool = True) -> bool:
    if classified_only:
        return bool(row["classified"]) and row["score"] >= threshold
    return row["rawScore"] >= threshold


def confusion(scored: list[dict], threshold: float, *, classified_only: bool = True):
    tp = fp = fn = tn = 0
    wrong = []
    for row in scored:
        predicted = is_predicted(row, threshold, classified_only=classified_only)
        actual = bool(row["label"])
        if predicted and actual:
            tp += 1
        elif predicted:
            fp += 1
            wrong.append(("false positive", row))
        elif actual:
            fn += 1
            wrong.append(("miss", row))
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {
        "threshold": threshold,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "fpr": fpr,
        "accuracy": (tp + tn) / len(scored) if scored else 0.0,
    }, wrong


def per_category_metrics(scored: list[dict], threshold: float):
    """Compute per-category precision, recall, F1, exact match, and macro averages."""
    actual_cats = {r.get("category") or "unknown" for r in scored if r.get("label")}
    pred_cats = {
        r["family"]
        for r in scored
        if is_predicted(r, threshold, classified_only=True) and r["family"] in vc.FIXES
    }
    all_cats = sorted(actual_cats | pred_cats)
    stats: dict[str, dict] = {
        cat: {
            "total": 0,
            "caught": 0,
            "exact": 0,
            "predicted": 0,
            "cleanFp": 0,
            "wrongCatFp": 0,
        }
        for cat in all_cats
    }
    for row in scored:
        actual_label = bool(row.get("label"))
        actual_cat = (row.get("category") or "unknown") if actual_label else "none"
        predicted = is_predicted(row, threshold, classified_only=True)
        pred_cat = row["family"] if predicted else "none"
        if actual_label:
            stats[actual_cat]["total"] += 1
            if predicted:
                stats[actual_cat]["caught"] += 1
                if pred_cat == actual_cat:
                    stats[actual_cat]["exact"] += 1
        if predicted and pred_cat in stats:
            stats[pred_cat]["predicted"] += 1
            if not actual_label:
                stats[pred_cat]["cleanFp"] += 1
            elif actual_cat != pred_cat:
                stats[pred_cat]["wrongCatFp"] += 1

    out: dict[str, dict] = {}
    for cat in all_cats:
        b = stats[cat]
        total = b["total"]
        predicted = b["predicted"]
        caught = b["caught"]
        exact = b["exact"]
        recall = caught / total if total else 0.0
        exact_recall = exact / total if total else 0.0
        precision = exact / predicted if predicted else 0.0
        binary_precision = (predicted - b["cleanFp"]) / predicted if predicted else 0.0
        f1 = 2 * precision * exact_recall / (precision + exact_recall) if (precision + exact_recall) else 0.0
        out[cat] = {
            "total": total,
            "caught": caught,
            "exact": exact,
            "predicted": predicted,
            "cleanFp": b["cleanFp"],
            "wrongCatFp": b["wrongCatFp"],
            "recall": recall,
            "exactRecall": exact_recall,
            "precision": precision,
            "binaryPrecision": binary_precision,
            "f1": f1,
            "exactMatch": exact / caught if caught else 0.0,
        }
    labeled_cats = [out[c] for c in sorted(actual_cats)]
    macro_recall = sum(v["recall"] for v in labeled_cats) / len(labeled_cats) if labeled_cats else 0.0
    macro_exact_recall = (
        sum(v["exactRecall"] for v in labeled_cats) / len(labeled_cats) if labeled_cats else 0.0
    )
    macro_precision = sum(v["precision"] for v in labeled_cats) / len(labeled_cats) if labeled_cats else 0.0
    macro_f1 = sum(v["f1"] for v in labeled_cats) / len(labeled_cats) if labeled_cats else 0.0
    return out, {
        "macroRecall": macro_recall,
        "macroExactRecall": macro_exact_recall,
        "macroPrecision": macro_precision,
        "macroF1": macro_f1,
    }


def per_category_recall(scored: list[dict], threshold: float):
    """Backward-compatible helper returning (per_category_dict, macro_recall)."""
    out, macros = per_category_metrics(scored, threshold)
    return out, macros["macroRecall"]


def confusion_matrix(scored: list[dict], threshold: float) -> dict[str, dict[str, int]]:
    """Matrix mapping actual category ('none' for clean) -> {predicted category: count}."""
    matrix: dict[str, dict[str, int]] = {}
    for row in scored:
        actual = (row.get("category") or "unknown") if row.get("label") else "none"
        predicted = row["family"] if is_predicted(row, threshold, classified_only=True) else "none"
        bucket = matrix.setdefault(actual, {})
        bucket[predicted] = bucket.get(predicted, 0) + 1
    return {k: dict(sorted(v.items())) for k, v in sorted(matrix.items())}


def pr_auc(scored: list[dict], *, score_key: str = "score") -> float:
    """Exact Average Precision (step-function area under precision-recall curve)."""
    total_pos = sum(1 for r in scored if r.get("label"))
    if total_pos == 0:
        return 0.0
    ranked = sorted(scored, key=lambda r: (-float(r[score_key]), 0 if r.get("label") else 1))
    # Group tied scores so rank ordering within ties does not bias AP.
    tp = 0
    seen = 0
    ap = 0.0
    i = 0
    n = len(ranked)
    while i < n:
        j = i
        s = float(ranked[i][score_key])
        group_pos = 0
        while j < n and float(ranked[j][score_key]) == s:
            if ranked[j].get("label"):
                group_pos += 1
            j += 1
        seen += j - i
        tp += group_pos
        if group_pos > 0:
            ap += (tp / seen) * (group_pos / total_pos)
        i = j
    return ap


def roc_auc(scored: list[dict], *, score_key: str = "score") -> float:
    """Exact ROC-AUC via tie-aware Mann-Whitney U statistic."""
    positives = [float(r[score_key]) for r in scored if r.get("label")]
    negatives = [float(r[score_key]) for r in scored if not r.get("label")]
    if not positives or not negatives:
        return 0.0
    wins = 0.0
    for p in positives:
        for neg in negatives:
            if p > neg:
                wins += 1.0
            elif p == neg:
                wins += 0.5
    return wins / (len(positives) * len(negatives))


def calibration_metrics(scored: list[dict], *, score_key: str = "score", bins: int = 10) -> dict:
    """Compute Brier score and Expected Calibration Error across equal-width bins."""
    if not scored:
        return {"brier": 0.0, "ece": 0.0, "bins": []}
    n = len(scored)
    brier = sum((float(r[score_key]) - (1.0 if r.get("label") else 0.0)) ** 2 for r in scored) / n
    bin_rows: list[list[dict]] = [[] for _ in range(bins)]
    for r in scored:
        p = max(0.0, min(1.0, float(r[score_key])))
        idx = min(bins - 1, int(p * bins))
        bin_rows[idx].append(r)
    ece = 0.0
    reliability = []
    for idx, bucket in enumerate(bin_rows):
        lo = idx / bins
        hi = (idx + 1) / bins
        if not bucket:
            continue
        mean_pred = sum(float(r[score_key]) for r in bucket) / len(bucket)
        actual_rate = sum(1.0 for r in bucket if r.get("label")) / len(bucket)
        ece += (len(bucket) / n) * abs(actual_rate - mean_pred)
        reliability.append({
            "binLow": round(lo, 2),
            "binHigh": round(hi, 2),
            "count": len(bucket),
            "meanPred": round(mean_pred, 4),
            "actualRate": round(actual_rate, 4),
        })
    return {"brier": brier, "ece": ece, "bins": reliability}


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (pos - lo) * (sorted_vals[hi] - sorted_vals[lo])


def bootstrap_ci(
    scored: list[dict],
    threshold: float,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, list[float]]:
    """Deterministic percentile 95% bootstrap CIs for precision, recall, F1, and macro F1."""
    n = len(scored)
    if n == 0:
        return {k: [0.0, 0.0] for k in ("precision", "recall", "f1", "macroF1")}
    rng = random.Random(seed)
    precs: list[float] = []
    recs: list[float] = []
    f1s: list[float] = []
    macro_f1s: list[float] = []
    for _ in range(resamples):
        sample = [scored[rng.randrange(n)] for _ in range(n)]
        c, _ = confusion(sample, threshold, classified_only=True)
        _, macros = per_category_metrics(sample, threshold)
        if c["tp"] + c["fp"] > 0:
            precs.append(c["precision"])
        if c["tp"] + c["fn"] > 0:
            recs.append(c["recall"])
            f1s.append(c["f1"])
            macro_f1s.append(macros["macroF1"])
    out = {}
    for name, vals in (
        ("precision", precs),
        ("recall", recs),
        ("f1", f1s),
        ("macroF1", macro_f1s),
    ):
        vals.sort()
        out[name] = [round(_percentile(vals, 0.025), 4), round(_percentile(vals, 0.975), 4)]
    return out


def mcnemar_exact_p(fixed: int, regressed: int) -> float:
    """Exact two-sided McNemar test p-value via binomial distribution on discordant pairs."""
    n = fixed + regressed
    if n == 0:
        return 1.0
    k = min(fixed, regressed)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def compare_baselines(
    current_scored: list[dict],
    baseline_payload: dict,
    threshold: float,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict:
    """Compare current scored rows against a saved baseline artifact with paired stats."""
    base_preds = baseline_payload.get("predictions") or []
    base_by_key = {p.get("key") or _row_key(p): p for p in base_preds}
    paired = []
    for row in current_scored:
        k = _row_key(row)
        base = base_by_key.get(k)
        if base is not None:
            paired.append((row, base))
    if not paired:
        raise ValueError("baseline has no overlapping rows with the evaluated corpus")

    cur_rows = [cur for cur, _ in paired]
    base_rows = [
        {
            "sentence": base["sentence"],
            "source": base.get("source", ""),
            "label": base["label"],
            "category": base.get("category", "none"),
            "score": float(base["score"]),
            "rawScore": float(base.get("rawScore", base["score"])),
            "family": base.get("family", "none"),
            "classified": bool(base.get("classified", base.get("family") in vc.FIXES)),
        }
        for _, base in paired
    ]
    base_thr = float(baseline_payload.get("threshold", threshold))
    cur_conf, _ = confusion(cur_rows, threshold, classified_only=True)
    base_conf, _ = confusion(base_rows, base_thr, classified_only=True)
    _, cur_macros = per_category_metrics(cur_rows, threshold)
    _, base_macros = per_category_metrics(base_rows, base_thr)

    fixed_rows = []
    regressed_rows = []
    for cur, base in zip(cur_rows, base_rows):
        actual = bool(cur["label"])
        cur_ok = is_predicted(cur, threshold, classified_only=True) == actual
        base_ok = is_predicted(base, base_thr, classified_only=True) == actual
        if cur_ok and not base_ok:
            fixed_rows.append({
                "sentence": cur["sentence"],
                "label": cur["label"],
                "category": cur.get("category", "none"),
                "baselineScore": round(base["score"], 3),
                "currentScore": round(cur["score"], 3),
            })
        elif base_ok and not cur_ok:
            regressed_rows.append({
                "sentence": cur["sentence"],
                "label": cur["label"],
                "category": cur.get("category", "none"),
                "baselineScore": round(base["score"], 3),
                "currentScore": round(cur["score"], 3),
            })

    rng = random.Random(seed)
    n = len(cur_rows)
    delta_f1s: list[float] = []
    for _ in range(resamples):
        idxs = [rng.randrange(n) for _ in range(n)]
        c_sample = [cur_rows[i] for i in idxs]
        b_sample = [base_rows[i] for i in idxs]
        c_f1 = confusion(c_sample, threshold, classified_only=True)[0]["f1"]
        b_f1 = confusion(b_sample, base_thr, classified_only=True)[0]["f1"]
        delta_f1s.append(c_f1 - b_f1)
    delta_f1s.sort()

    return {
        "commonRows": n,
        "baselineThreshold": base_thr,
        "baselineF1": round(base_conf["f1"], 4),
        "currentF1": round(cur_conf["f1"], 4),
        "deltaPrecision": round(cur_conf["precision"] - base_conf["precision"], 4),
        "deltaRecall": round(cur_conf["recall"] - base_conf["recall"], 4),
        "deltaF1": round(cur_conf["f1"] - base_conf["f1"], 4),
        "deltaMacroF1": round(cur_macros["macroF1"] - base_macros["macroF1"], 4),
        "deltaF1Ci95": [round(_percentile(delta_f1s, 0.025), 4), round(_percentile(delta_f1s, 0.975), 4)],
        "fixedCount": len(fixed_rows),
        "regressedCount": len(regressed_rows),
        "mcnemarP": round(mcnemar_exact_p(len(fixed_rows), len(regressed_rows)), 6),
        "fixedRows": fixed_rows[:20],
        "regressedRows": regressed_rows[:20],
    }


def repeat_stability(runs: list[list[dict]], threshold: float) -> dict:
    """Measure prediction flip rate and per-row score standard deviation across repeats."""
    if len(runs) <= 1:
        return {"repeats": len(runs), "flipRate": 0.0, "flippedRows": 0, "meanScoreStd": 0.0, "f1ByRepeat": []}
    n_rows = len(runs[0])
    flipped = 0
    stds = []
    for idx in range(n_rows):
        preds = [is_predicted(run[idx], threshold, classified_only=True) for run in runs]
        if len(set(preds)) > 1:
            flipped += 1
        scores = [float(run[idx]["score"]) for run in runs]
        mean = sum(scores) / len(scores)
        var = sum((s - mean) ** 2 for s in scores) / len(scores)
        stds.append(math.sqrt(var))
    f1_by_repeat = [round(confusion(run, threshold, classified_only=True)[0]["f1"], 4) for run in runs]
    return {
        "repeats": len(runs),
        "flipRate": round(flipped / n_rows, 4) if n_rows else 0.0,
        "flippedRows": flipped,
        "meanScoreStd": round(sum(stds) / len(stds), 4) if stds else 0.0,
        "f1ByRepeat": f1_by_repeat,
    }


def evaluate_gates(
    summary: dict,
    macro_f1: float,
    comparison: dict | None,
    *,
    min_f1: float | None = None,
    min_precision: float | None = None,
    min_recall: float | None = None,
    min_macro_f1: float | None = None,
    max_drop: float | None = None,
) -> list[str]:
    failures = []
    if min_f1 is not None and summary["f1"] < min_f1:
        failures.append(f"F1 {summary['f1']:.4f} < min-f1 {min_f1:.4f}")
    if min_precision is not None and summary["precision"] < min_precision:
        failures.append(f"precision {summary['precision']:.4f} < min-precision {min_precision:.4f}")
    if min_recall is not None and summary["recall"] < min_recall:
        failures.append(f"recall {summary['recall']:.4f} < min-recall {min_recall:.4f}")
    if min_macro_f1 is not None and macro_f1 < min_macro_f1:
        failures.append(f"macro-F1 {macro_f1:.4f} < min-macro-f1 {min_macro_f1:.4f}")
    if max_drop is not None and comparison is not None and comparison["deltaF1"] < -max_drop:
        failures.append(
            f"deltaF1 {comparison['deltaF1']:+.4f} exceeds max-drop -{max_drop:.4f}"
        )
    return failures


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Evaluate voicecheck against labeled public Markdown corpora with calibration, CIs, and regression diffing.",
    )
    parser.add_argument("--heldout", action="store_true", help="Evaluate frozen held-out split (heldout.jsonl) at shipped threshold.")
    parser.add_argument("--corpus", metavar="PATH", help="Evaluate a custom JSONL corpus file.")
    parser.add_argument("--threshold", type=float, default=None, help="Score at a single explicit threshold.")
    parser.add_argument("--sweep", action="store_true", help="Force threshold sweep even with --heldout.")
    parser.add_argument("--stored-context", action="store_true", help="Use stored context strings instead of fetching pinned GitHub sources.")
    parser.add_argument("--model", default=None, help="Override decision model ID.")
    parser.add_argument("--repeats", type=int, default=1, help="Repeat scoring N times to measure flip rate and score variance.")
    parser.add_argument("--save-baseline", metavar="PATH", help="Save full JSON evaluation artifact (including per-row predictions) to PATH.")
    parser.add_argument("--compare", metavar="PATH", help="Compare against a saved baseline JSON artifact with paired bootstrap and McNemar test.")
    parser.add_argument("--min-f1", type=float, default=None, help="Exit 1 if F1 falls below this threshold.")
    parser.add_argument("--min-precision", type=float, default=None, help="Exit 1 if precision falls below this threshold.")
    parser.add_argument("--min-recall", type=float, default=None, help="Exit 1 if recall falls below this threshold.")
    parser.add_argument("--min-macro-f1", type=float, default=None, help="Exit 1 if macro category F1 falls below this threshold.")
    parser.add_argument("--max-drop", type=float, default=None, help="With --compare, exit 1 if F1 drops by more than this amount.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print full machine-readable JSON output.")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    if args.repeats < 1:
        print("run.py: --repeats must be >= 1", file=sys.stderr)
        return 2

    path = args.corpus or os.path.join(HERE, "heldout.jsonl" if args.heldout else "corpus.jsonl")
    try:
        with open(path, encoding="utf-8") as corpus:
            rows = [json.loads(line) for line in corpus if line.strip()]
    except (OSError, ValueError) as error:
        print(f"run.py: cannot read corpus ({error})", file=sys.stderr)
        return 2
    if not rows:
        print("run.py: corpus must contain at least one row", file=sys.stderr)
        return 2

    baseline_payload = None
    if args.compare:
        try:
            with open(args.compare, encoding="utf-8") as bf:
                baseline_payload = json.load(bf)
        except (OSError, ValueError) as error:
            print(f"run.py: cannot read baseline ({error})", file=sys.stderr)
            return 2

    key = os.environ.get("AI_GATEWAY_API_KEY", "").strip()
    if not key:
        print("run.py: needs AI_GATEWAY_API_KEY", file=sys.stderr)
        return 2

    strata = sorted({r.get("stratum", "all") for r in rows})
    model = args.model or vc.DEFAULT_MODEL
    started = time.monotonic()
    repeat_runs: list[list[dict]] = []
    total_cost = 0.0
    for _ in range(args.repeats):
        scored_run, run_cost = score_corpus(
            rows, key, args.stored_context, model=model, return_cost=True
        )
        repeat_runs.append(scored_run)
        total_cost += run_cost
    elapsed = int((time.monotonic() - started) * 1000)
    scored = repeat_runs[0]

    # Never snoop thresholds on heldout unless --sweep is explicitly requested.
    if args.threshold is not None:
        thresholds = [args.threshold]
        eval_threshold = args.threshold
    elif args.heldout and not args.sweep:
        thresholds = [vc.DEFAULT_THRESHOLD]
        eval_threshold = vc.DEFAULT_THRESHOLD
    else:
        thresholds = list(SWEEP)
        eval_threshold = vc.DEFAULT_THRESHOLD

    results = [confusion(scored, t, classified_only=True)[0] for t in thresholds]
    raw_results = [confusion(scored, t, classified_only=False)[0] for t in thresholds]
    best = (
        eval_threshold
        if (args.heldout and not args.sweep and args.threshold is None)
        else max(results, key=lambda r: (r["f1"], r["precision"]))["threshold"]
    )
    summary, wrong = confusion(scored, eval_threshold, classified_only=True)
    positives = [r for r in scored if r["label"]]
    negatives = [r for r in scored if not r["label"]]
    mean_pos = sum(r["rawScore"] for r in positives) / len(positives) if positives else 0.0
    mean_neg = sum(r["rawScore"] for r in negatives) / len(negatives) if negatives else 0.0
    cat_stats, macros = per_category_metrics(scored, eval_threshold)
    matrix = confusion_matrix(scored, eval_threshold)
    rank_metrics = {
        "prAuc": round(pr_auc(scored, score_key="score"), 4),
        "rawPrAuc": round(pr_auc(scored, score_key="rawScore"), 4),
        "rocAuc": round(roc_auc(scored, score_key="score"), 4),
        "rawRocAuc": round(roc_auc(scored, score_key="rawScore"), 4),
    }
    calibration = calibration_metrics(scored, score_key="score")
    ci95 = bootstrap_ci(scored, eval_threshold)
    stability = repeat_stability(repeat_runs, eval_threshold) if args.repeats > 1 else None
    comparison = (
        compare_baselines(scored, baseline_payload, eval_threshold)
        if baseline_payload is not None
        else None
    )
    gate_failures = evaluate_gates(
        summary,
        macros["macroF1"],
        comparison,
        min_f1=args.min_f1,
        min_precision=args.min_precision,
        min_recall=args.min_recall,
        min_macro_f1=args.min_macro_f1,
        max_drop=args.max_drop,
    )

    payload = {
        "corpus": os.path.basename(path),
        "threshold": eval_threshold,
        "summary": summary,
        "sweep": results,
        "rawSweep": raw_results,
        "best": best,
        "sentences": len(scored),
        "positives": len(positives),
        "negatives": len(negatives),
        "meanScorePositives": round(mean_pos, 3),
        "meanScoreNegatives": round(mean_neg, 3),
        "macroCategoryRecall": round(macros["macroRecall"], 4),
        "macroCategoryExactRecall": round(macros["macroExactRecall"], 4),
        "macroCategoryPrecision": round(macros["macroPrecision"], 4),
        "macroCategoryF1": round(macros["macroF1"], 4),
        "perCategory": cat_stats,
        "confusionMatrix": matrix,
        "rankMetrics": rank_metrics,
        "calibration": {
            "brier": round(calibration["brier"], 4),
            "ece": round(calibration["ece"], 4),
            "bins": calibration["bins"],
        },
        "bootstrap95": ci95,
        "elapsedMs": elapsed,
        "costUsd": round(total_cost, 6),
        "model": model,
        "rowsFromSource": sum(1 for r in scored if r["fromSource"]),
        "gates": {"passed": not gate_failures, "failures": gate_failures},
    }
    if stability is not None:
        payload["stability"] = stability
    if comparison is not None:
        payload["comparison"] = comparison

    if args.save_baseline:
        artifact = {
            **payload,
            "predictions": [
                {
                    "key": _row_key(r),
                    "source": r.get("source", ""),
                    "sentence": r["sentence"],
                    "label": r["label"],
                    "category": r.get("category", "none"),
                    "score": round(float(r["score"]), 6),
                    "rawScore": round(float(r["rawScore"]), 6),
                    "family": r["family"],
                    "classified": bool(r["classified"]),
                    "predicted": is_predicted(r, eval_threshold, classified_only=True),
                }
                for r in scored
            ],
        }
        os.makedirs(os.path.dirname(os.path.abspath(args.save_baseline)), exist_ok=True)
        with open(args.save_baseline, "w", encoding="utf-8") as bf:
            json.dump(artifact, bf, indent=2)

    if args.as_json:
        print(json.dumps(payload, indent=2))
        return 0 if not gate_failures else 1

    rebuilt = payload["rowsFromSource"]
    print(f"context: {rebuilt} of {len(scored)} rows rebuilt from their pinned source, {len(scored) - rebuilt} use stored context")
    print(f"{len(scored)} sentences: {len(positives)} violations ({len(positives)/len(scored):.1%}), {len(negatives)} clean")
    print(
        f"decision mean raw score {mean_pos:.2f} on violations and {mean_neg:.2f} on clean "
        f"({elapsed} ms, ${total_cost:.4f})"
    )
    print(
        f"rank & calibration: PR-AUC {rank_metrics['prAuc']:.3f} (raw {rank_metrics['rawPrAuc']:.3f}) | "
        f"ROC-AUC {rank_metrics['rocAuc']:.3f} | Brier {calibration['brier']:.4f} | ECE {calibration['ece']:.4f}"
    )
    print(
        f"95% bootstrap CI at {eval_threshold:.2f}: "
        f"prec {summary['precision']:.2f} {ci95['precision']} | "
        f"rec {summary['recall']:.2f} {ci95['recall']} | "
        f"F1 {summary['f1']:.2f} {ci95['f1']} | "
        f"macro-F1 {macros['macroF1']:.2f} {ci95['macroF1']}\n"
    )

    print("Classified-only (requires a named problem category):")
    print(f"{'thr':>5} {'prec':>6} {'rec':>6} {'F1':>6} {'acc':>6} {'fpr':>6}   tp  fp  fn  tn")
    for result in results:
        mark = " <-" if result["threshold"] == best else ""
        print(
            f"{result['threshold']:5.2f} {result['precision']:6.2f} {result['recall']:6.2f} "
            f"{result['f1']:6.2f} {result['accuracy']:6.2f} {result['fpr']:6.2f}  "
            f"{result['tp']:3} {result['fp']:3} {result['fn']:3} {result['tn']:3}{mark}"
        )

    print("\nAll scores (including unclassified):")
    print(f"{'thr':>5} {'prec':>6} {'rec':>6} {'F1':>6} {'acc':>6} {'fpr':>6}   tp  fp  fn  tn")
    for result in raw_results:
        print(
            f"{result['threshold']:5.2f} {result['precision']:6.2f} {result['recall']:6.2f} "
            f"{result['f1']:6.2f} {result['accuracy']:6.2f} {result['fpr']:6.2f}  "
            f"{result['tp']:3} {result['fp']:3} {result['fn']:3} {result['tn']:3}"
        )

    if cat_stats:
        print(
            f"\nper-category metrics at {eval_threshold:.2f} "
            f"(macro recall {macros['macroRecall']:.2f}, macro exact-F1 {macros['macroF1']:.2f}):"
        )
        print(f"  {'category':14} {'sup':>3} {'pred':>4} {'exact':>5} {'cleanFP':>7} {'prec':>6} {'rec':>6} {'F1':>6}")
        for cat, st in cat_stats.items():
            print(
                f"  {cat:14} {st['total']:3} {st['predicted']:4} {st['exact']:5} "
                f"{st['cleanFp']:7} {st['precision']:6.2f} {st['recall']:6.2f} {st['f1']:6.2f}"
            )

    if stability is not None:
        print(
            f"\nrepeat stability ({stability['repeats']} runs): "
            f"flip rate {stability['flipRate']:.2%} ({stability['flippedRows']}/{len(scored)}), "
            f"mean score std {stability['meanScoreStd']:.4f}, F1s {stability['f1ByRepeat']}"
        )

    if comparison is not None:
        print(
            f"\nbaseline comparison ({comparison['commonRows']} common rows, "
            f"baseline F1 {comparison['baselineF1']:.4f} -> {comparison['currentF1']:.4f}):"
        )
        print(
            f"  deltaF1 {comparison['deltaF1']:+.4f} (95% paired CI {comparison['deltaF1Ci95']}), "
            f"deltaPrec {comparison['deltaPrecision']:+.4f}, deltaRec {comparison['deltaRecall']:+.4f}, "
            f"deltaMacroF1 {comparison['deltaMacroF1']:+.4f}"
        )
        print(
            f"  flips: {comparison['fixedCount']} fixed, {comparison['regressedCount']} regressed "
            f"(McNemar exact p={comparison['mcnemarP']:.4g})"
        )

    print(f"\nat {eval_threshold:.2f} (classified-only), per stratum:")
    for stratum in strata:
        group = [r for r in scored if r.get("stratum", "all") == stratum]
        result, _ = confusion(group, eval_threshold, classified_only=True)
        print(
            f"  {stratum:28} tp {result['tp']:2} fp {result['fp']:2} fn {result['fn']:2} "
            f"| precision {result['precision']:.2f} recall {result['recall']:.2f}"
        )

    if wrong:
        print(f"\nmistakes at {eval_threshold:.2f} (showing up to 30):")
        for kind, row in wrong[:30]:
            print(
                f"  {kind:14} score={row['score']:.2f} raw={row['rawScore']:.2f} "
                f"cat={row['family']:13}  {row['sentence'][:110]}"
            )

    if gate_failures:
        print("\nGATE FAILED:")
        for msg in gate_failures:
            print(f"  - {msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
