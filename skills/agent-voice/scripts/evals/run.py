#!/usr/bin/env python3
"""Score voicecheck against public Markdown paragraphs.

The development corpus holds single sentences sampled from public Markdown
documents and labeled against the current SKILL.md. The sample is random within
each document kind, so precision and recall do not estimate natural prevalence.
The phrase pass selects candidates and the decision call scores them at or above
the threshold.

Each row's source URL pins a file at a commit. The evaluator downloads that file
once into ~/.cache/voicecheck/corpus-sources and sends the model the sentences
and context voicecheck itself would build from it. Rows without a loadable
source use the context stored in the row.

Rows are split by source file into train and test (split.json, fixed seed), so
no document contributes to both halves. Four methods are scored on each half:
the phrase pass alone, a pattern-precision rule, the model pass at the shipped
threshold, and the model score blended with smoothed train pattern precision
(priors.py; this blend ranks findings in voicecheck but does not flag them,
because it failed the fixture guardrail). Ranking quality is average precision
over the candidates, for the old ranking key and the shipped one. Everything
fitted (pattern precision, blend weights and threshold) uses train rows only.

    ./run.py                   # by-file tables, pattern table, bootstrap lift
    ./run.py --sweep           # also sweep the model threshold on all rows
    ./run.py --threshold 0.5   # sweep a single threshold (implies --sweep)
    ./run.py --json
    ./run.py --stored-context  # use each row's stored context instead
    ./run.py --save-scores F   # write per-row model scores to F
    ./run.py --scores F        # reuse saved scores; no network or model call
    ./run.py --resplit         # rewrite split.json from the corpus
"""

from __future__ import annotations

import json
import os
import random
import re
import urllib.error
import urllib.parse
import urllib.request
import sys
import time
from importlib.machinery import SourceFileLoader

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import priors as priors_lib  # noqa: E402

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "voicecheck")
vc = SourceFileLoader("voicecheck_tool", TOOL).load_module()

SWEEP = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7)
CHUNK = 20
SPLIT_SEED = 20240611
SPLIT_PATH = os.path.join(HERE, "split.json")
PRECISION_RULE = 0.5
BLEND_METHOD = "blend, not shipped"
BOOTSTRAP_SEED = 7
BOOTSTRAP_ROUNDS = 2000
# The ranking key before measured precision: model score times a hand-set prior
# per pattern, 0.5 for the rest. Kept only as the comparison baseline.
OLD_RANK_PRIORS = {
    "candor grading": 1.00, "gets no X at all": 1.00, "vibe word": 0.78, "evidence framing": 0.50,
    "em-dash aside": 0.50, "ascribed intent": 0.50, "rather than": 0.35, "minimizer": 0.25, "instead of": 0.22,
}
BLEND_WEIGHTS = tuple(w / 10 for w in range(0, 11))
BLEND_THRESHOLDS = tuple(t / 100 for t in range(5, 100, 5))


RAW = re.compile(r"https://github\.com/([^/]+)/([^/]+)/blob/([0-9a-f]{7,40})/([^#]+)")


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


def tool_units(row, documents):
    """The sentences voicecheck would score for this row, with the context it would send.

    A row can hold more than one sentence; voicecheck scores each separately, so
    each becomes a unit and the row takes the highest score. A row whose source
    cannot be loaded, or whose text is not found in it, falls back to its stored
    context, and the second value reports which happened.
    """
    text = documents.get(row.get("source", "").split("#")[0])
    if text is not None:
        wanted = _norm(row["sentence"])
        units = [
            {"sentence": sentence, "context": context, "matched": _matches(sentence, block, first)}
            for _, sentence, block, context, first in vc.contextual_units(text)
            if _norm(sentence) and _norm(sentence) in wanted and wanted[:60] in _norm(block)
        ]
        if units:
            return units, True
    return [{"sentence": row["sentence"], "context": row.get("context", ""), "matched": _matches(row["sentence"], row["sentence"], True)}], False


def _matches(sentence, block, first):
    found, _ = vc.candidates(sentence)
    hits = list(found[0]["matched"]) if found else []
    if first:
        for name, _, pattern in vc.PATTERNS:
            if name in ("bold fragment", "emphasis lead-in") and re.search(pattern, block, re.IGNORECASE) and name not in hits:
                hits.append(name)
    return hits


def score_corpus(rows, key, stored_context=False):
    documents = {}
    if not stored_context:
        for source in {r.get("source", "").split("#")[0] for r in rows}:
            text = fetch_source(source)
            if text is not None:
                documents[source] = text
    expanded = [tool_units(row, documents) for row in rows]
    items = [unit for units, _ in expanded for unit in units]
    scores = []
    for start in range(0, len(items), CHUNK):
        chunk = items[start : start + CHUNK]
        answers, _ = vc.ask(
            [{"offset": i, "line": i + 1, "sentence": u["sentence"], "matched": ["corpus"], "context": u["context"]} for i, u in enumerate(chunk)],
            vc.DEFAULT_MODEL, key, timeout=90,
        )
        for index in range(len(chunk)):
            answer = answers.get(f"g{index}") or {}
            scores.append(((answer.get("probabilities") or {}).get("problem", 0.0), (answers.get(f"f{index}") or {}).get("choice") or "none"))
    scored = []
    position = 0
    for row, (units, from_source) in zip(rows, expanded):
        unit_scores = scores[position : position + len(units)]
        position += len(units)
        # The row counts as reported when any of its sentences would be: a phrase
        # match selected it and its decision score crosses the threshold.
        reported = [s for u, s in zip(units, unit_scores) if u["matched"]]
        best = max(reported or unit_scores, key=lambda s: s[0])
        scored.append({
            **row,
            "candidate": bool(reported),
            "matched": sorted({m for u in units for m in u["matched"]}),
            "score": best[0],
            "family": best[1],
            "fromSource": from_source,
        })
    return scored


# --- Pure functions: split, metrics, pattern precision, blending, bootstrap. ---


def source_file(row) -> str:
    """The document a row came from; rows from one file share a split."""
    return (row.get("source") or "").split("#")[0]


def make_split(rows, seed=SPLIT_SEED):
    """Assign each source file to "train" or "test", stratified by kind.

    Files are placed whole. Within each kind, the largest files go first, each
    to the half furthest below its target of half the kind's rows, so the halves
    stay close in size even though files are lumpy. Ties break by seeded shuffle.
    A file with several kinds is stratified by its majority kind.
    """
    rng = random.Random(seed)
    files = {}
    for row in rows:
        files.setdefault(source_file(row), []).append(row)
    by_kind = {}
    for name, group in files.items():
        kinds = [r.get("kind", "all") for r in group]
        by_kind.setdefault(max(sorted(set(kinds)), key=kinds.count), []).append(name)
    assignment = {}
    for kind in sorted(by_kind):
        names = sorted(by_kind[kind])
        rng.shuffle(names)
        names.sort(key=lambda n: -len(files[n]))
        total = sum(len(files[n]) for n in names)
        filled = {"train": 0, "test": 0}
        for name in names:
            deficit = {half: total / 2 - filled[half] for half in filled}
            half = max(("train", "test"), key=lambda h: deficit[h]) if deficit["train"] != deficit["test"] else rng.choice(("train", "test"))
            assignment[name] = half
            filled[half] += len(files[name])
    return {"seed": seed, "files": dict(sorted(assignment.items()))}


def load_split(rows, path=SPLIT_PATH, resplit=False):
    """The stored split, written first if absent. Every run reuses the stored file."""
    if resplit or not os.path.exists(path):
        split = make_split(rows)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(split, f, indent=1)
            f.write("\n")
        return split
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def apply_split(rows, split):
    """(train, test) row lists. A source file missing from the split is an error."""
    files = split["files"]
    missing = sorted({source_file(r) for r in rows} - set(files))
    if missing:
        raise ValueError(f"split.json has no entry for {len(missing)} source file(s); rerun with --resplit")
    return ([r for r in rows if files[source_file(r)] == "train"],
            [r for r in rows if files[source_file(r)] == "test"])


def prf(predicted, actual):
    """Precision, recall and F1 of parallel boolean sequences, plus tp/fp/fn."""
    tp = sum(1 for p, a in zip(predicted, actual) if p and a)
    fp = sum(1 for p, a in zip(predicted, actual) if p and not a)
    fn = sum(1 for p, a in zip(predicted, actual) if a and not p)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def pattern_precision(train):
    """Per pattern: (hits, violations) over train rows the phrase pass selected."""
    stats = {}
    for row in train:
        if not row["candidate"]:
            continue
        for name in row["matched"]:
            hits, violations = stats.get(name, (0, 0))
            stats[name] = (hits + 1, violations + (1 if row["label"] else 0))
    return {name: v / h for name, (h, v) in stats.items()}


def candidate_base_rate(train):
    candidates = [r for r in train if r["candidate"]]
    return sum(1 for r in candidates if r["label"]) / len(candidates) if candidates else 0.0


def predict_phrase(rows):
    return [bool(r["candidate"]) for r in rows]


def predict_pattern_rule(rows, precision, cutoff=PRECISION_RULE):
    """Flag when any matched pattern had train precision at or above the cutoff."""
    return [bool(r["candidate"]) and any(precision.get(m, 0.0) >= cutoff for m in r["matched"]) for r in rows]


def predict_model(rows, threshold=None):
    threshold = vc.DEFAULT_THRESHOLD if threshold is None else threshold
    return [bool(r["candidate"]) and r["score"] >= threshold for r in rows]


def blend_score(row, precision, fallback, weight):
    """weight * model score + (1 - weight) * best train precision among matched patterns.

    A pattern with no train hits counts as the train candidate base rate.
    """
    prior = max((precision.get(m, fallback) for m in row["matched"]), default=fallback)
    return weight * row["score"] + (1 - weight) * prior


def predict_blend(rows, precision, fallback, weight, threshold):
    return [bool(r["candidate"]) and blend_score(r, precision, fallback, weight) >= threshold for r in rows]


def fit_blend(train, precision, fallback):
    """The (weight, threshold) maximizing train F1; ties prefer fewer flags, then lower weight.

    Pattern precision here was computed on the same train rows, so the fit is
    optimistic on train; the test half is the honest number.
    """
    actual = [bool(r["label"]) for r in train]
    best = None
    for weight in BLEND_WEIGHTS:
        for threshold in BLEND_THRESHOLDS:
            predicted = predict_blend(train, precision, fallback, weight, threshold)
            key = (prf(predicted, actual)["f1"], -sum(predicted), -weight)
            if best is None or key > best[0]:
                best = (key, weight, threshold)
    return best[1], best[2]


def f1_of(predicted, actual):
    return prf(predicted, actual)["f1"]


def paired_bootstrap(pred_a, pred_b, actual, rounds=BOOTSTRAP_ROUNDS, seed=BOOTSTRAP_SEED):
    """F1(a) - F1(b) on the rows, with a 95% percentile interval over row resamples.

    Both methods are scored on the same resampled rows each round.
    """
    n = len(actual)
    rng = random.Random(seed)
    point = f1_of(pred_a, actual) - f1_of(pred_b, actual)
    diffs = []
    for _ in range(rounds):
        idx = [rng.randrange(n) for _ in range(n)]
        a = [pred_a[i] for i in idx]
        b = [pred_b[i] for i in idx]
        y = [actual[i] for i in idx]
        diffs.append(f1_of(a, y) - f1_of(b, y))
    diffs.sort()
    return point, diffs[int(0.025 * rounds)], diffs[min(rounds - 1, int(0.975 * rounds))]


def pattern_table(rows, precision, threshold=None):
    """Per pattern over the given rows: hits, violations, model true and false positives."""
    threshold = vc.DEFAULT_THRESHOLD if threshold is None else threshold
    table = {}
    for row in rows:
        if not row["candidate"]:
            continue
        for name in row["matched"]:
            entry = table.setdefault(name, {"hits": 0, "violations": 0, "model_tp": 0, "model_fp": 0})
            entry["hits"] += 1
            entry["violations"] += 1 if row["label"] else 0
            if row["score"] >= threshold:
                entry["model_tp" if row["label"] else "model_fp"] += 1
    for name, entry in table.items():
        entry["train_precision"] = precision.get(name)
    return table


def old_rank_key(row):
    prior = max((OLD_RANK_PRIORS.get(m, 0.5) for m in row["matched"]), default=0.5)
    return row["score"] * prior


def ranking_ap(rows, key):
    """Average precision of the phrase-pass candidates ranked by key(row), descending."""
    cands = [r for r in rows if r["candidate"]]
    return priors_lib.average_precision([key(r) for r in cands], [bool(r["label"]) for r in cands])


def evaluate_methods(train, test):
    """All methods on both halves, and old versus new ranking, fit on train only."""
    precision = pattern_precision(train)
    fallback = candidate_base_rate(train)
    smoothed = priors_lib.smoothed_priors(train, [n for n, _, _ in vc.PATTERNS])
    weight, blend_threshold = fit_blend(train, smoothed, fallback)
    rank_weight = priors_lib.fit_rank_weight(train, [n for n, _, _ in vc.PATTERNS])
    new_key = lambda r: priors_lib.blended_key(r, smoothed, fallback, rank_weight)
    out = {"precision": precision, "priors": smoothed,
           "blend": {"weight": weight, "threshold": blend_threshold, "fallback": fallback, "rankWeight": rank_weight},
           "ranking": {name: {"old": ranking_ap(rows, old_rank_key), "new": ranking_ap(rows, new_key),
                                     "model alone": ranking_ap(rows, lambda r: r["score"])}
                       for name, rows in (("train", train), ("test", test))},
           "splits": {}, "predictions": {}}
    for name, rows in (("train", train), ("test", test)):
        actual = [bool(r["label"]) for r in rows]
        preds = {
            "phrase pass alone": predict_phrase(rows),
            f"pattern precision >= {PRECISION_RULE}": predict_pattern_rule(rows, precision),
            f"model at {vc.DEFAULT_THRESHOLD}": predict_model(rows),
            BLEND_METHOD: predict_blend(rows, smoothed, fallback, weight, blend_threshold),
        }
        out["splits"][name] = {m: prf(p, actual) for m, p in preds.items()}
        out["predictions"][name] = (preds, actual)
    return out


def confusion(scored, threshold):
    tp = fp = fn = tn = 0
    wrong = []
    for row in scored:
        predicted = bool(row["candidate"]) and row["score"] >= threshold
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
    return {
        "threshold": threshold,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall, "f1": f1,
        "accuracy": (tp + tn) / len(scored) if scored else 0.0,
    }, wrong


def print_tables(train, test, ev, scored):
    for name, rows in (("train", train), ("test", test)):
        pos = sum(1 for r in rows if r["label"])
        files = len({source_file(r) for r in rows})
        print(f"\n{name}: {len(rows)} rows from {files} files, {pos} violations")
        print(f"  {'method':32} {'F1':>6} {'prec':>6} {'rec':>6}   tp  fp  fn")
        for method, m in ev["splits"][name].items():
            print(f"  {method:32} {m['f1']:6.3f} {m['precision']:6.3f} {m['recall']:6.3f}  {m['tp']:3} {m['fp']:3} {m['fn']:3}")
    b = ev["blend"]
    print(f"\nblend (not shipped): {b['weight']:.1f} x model score + {1 - b['weight']:.1f} x smoothed train pattern precision "
          f"(unseen pattern = train candidate base rate {b['fallback']:.2f}); flag at >= {b['threshold']:.2f}; "
          f"weight and threshold fit on train F1")
    print(f"\nranking over phrase-pass candidates, average precision (old key: model score x hand-set prior; "
          f"new key: {b['rankWeight']:.1f} x model score + {1 - b['rankWeight']:.1f} x smoothed train precision):")
    print(f"  {'split':6} {'candidates':>10} {'old AP':>7} {'new AP':>7} {'model-only AP':>14}")
    for name, rows in (("train", train), ("test", test)):
        r = ev["ranking"][name]
        print(f"  {name:6} {sum(1 for x in rows if x['candidate']):10} {r['old']:7.3f} {r['new']:7.3f} {r['model alone']:14.3f}")
    print("\ndecision rule, test F1:")
    print(f"  {'rule':32} {'F1':>6} {'prec':>6} {'rec':>6}")
    for label, key in (("old: model at %s" % vc.DEFAULT_THRESHOLD, f"model at {vc.DEFAULT_THRESHOLD}"),
                       ("new: model at %s (shipped)" % vc.DEFAULT_THRESHOLD, f"model at {vc.DEFAULT_THRESHOLD}"),
                       ("blend (rejected by fixtures)", BLEND_METHOD)):
        m = ev["splits"]["test"][key]
        print(f"  {label:32} {m['f1']:6.3f} {m['precision']:6.3f} {m['recall']:6.3f}")
    shipped = {n: round(v, 2) for n, v in vc.PRIORS.items()}
    fresh = {n: round(v, 2) for n, v in ev["priors"].items()}
    status = "match" if shipped == fresh and vc.RANK_WEIGHT == b["rankWeight"] else "DIFFER; rerun priors.py --write"
    print(f"voicecheck's embedded priors and ranking weight {status} the ones computed from this split")

    table = pattern_table(scored, ev["precision"])
    print(f"\nper pattern, all rows the phrase pass selected, model at {vc.DEFAULT_THRESHOLD}:")
    print(f"  {'pattern':28} {'hits':>5} {'viol':>5} {'trainP':>7} {'prior':>6} {'model tp':>9} {'model fp':>9}")
    seen = set(table)
    for name, _, _ in vc.PATTERNS:
        e = table.get(name, {"hits": 0, "violations": 0, "model_tp": 0, "model_fp": 0, "train_precision": None})
        tp_ = e.get("train_precision")
        print(f"  {name:28} {e['hits']:5} {e['violations']:5} {('%.2f' % tp_) if tp_ is not None else '    -':>7} {ev['priors'].get(name, float('nan')):6.2f} {e['model_tp']:9} {e['model_fp']:9}")
    for name in sorted(seen - {p[0] for p in vc.PATTERNS}):
        e = table[name]
        print(f"  {name:28} {e['hits']:5} {e['violations']:5} {'-':>7} {'-':>6} {e['model_tp']:9} {e['model_fp']:9}")

    preds, actual = ev["predictions"]["test"]
    model_key, rule_key = f"model at {vc.DEFAULT_THRESHOLD}", f"pattern precision >= {PRECISION_RULE}"
    point, lo, hi = paired_bootstrap(preds[model_key], preds[rule_key], actual)
    print(f"\nmodel lift over the pattern-precision rule, test F1: {point:+.3f} "
          f"(95% paired bootstrap interval {lo:+.3f} to {hi:+.3f}; {BOOTSTRAP_ROUNDS} resamples of {len(actual)} test rows, seed {BOOTSTRAP_SEED})")


def print_sweep(scored, threshold):
    results = [confusion(scored, t)[0] for t in ([threshold] if threshold is not None else SWEEP)]
    best = max(results, key=lambda r: (r["f1"], r["precision"]))["threshold"]
    print(f"\nmodel threshold sweep, all rows (the shipped threshold is {vc.DEFAULT_THRESHOLD}):")
    print(f"{'thr':>5} {'prec':>6} {'rec':>6} {'F1':>6} {'acc':>6}   tp fp fn tn")
    for result in results:
        mark = " <-" if result["threshold"] == best else ""
        print(f"{result['threshold']:5.2f} {result['precision']:6.2f} {result['recall']:6.2f} "
              f"{result['f1']:6.2f} {result['accuracy']:6.2f}  {result['tp']:3} {result['fp']:2} "
              f"{result['fn']:2} {result['tn']:2}{mark}")
    return results


def main(argv):
    as_json = "--json" in argv
    threshold = None
    if "--threshold" in argv:
        threshold = float(argv[argv.index("--threshold") + 1])
    sweep = "--sweep" in argv or threshold is not None
    path = os.path.join(HERE, "corpus.jsonl")
    stored_context = "--stored-context" in argv
    if "--corpus" in argv:
        path = argv[argv.index("--corpus") + 1]
    try:
        with open(path, encoding="utf-8") as corpus:
            rows = [json.loads(line) for line in corpus if line.strip()]
    except (OSError, ValueError) as error:
        print(f"run.py: cannot read corpus ({error})", file=sys.stderr)
        return 2
    if not rows:
        print("run.py: corpus must contain at least one row", file=sys.stderr)
        return 2

    started = time.monotonic()
    if "--scores" in argv:
        with open(argv[argv.index("--scores") + 1], encoding="utf-8") as f:
            scored = [json.loads(line) for line in f if line.strip()]
        if [r["sentence"] for r in scored] != [r["sentence"] for r in rows]:
            print("run.py: saved scores do not match the corpus", file=sys.stderr)
            return 2
    else:
        key = os.environ.get("AI_GATEWAY_API_KEY", "").strip()
        if not key:
            print("run.py: needs AI_GATEWAY_API_KEY", file=sys.stderr)
            return 2
        scored = score_corpus(rows, key, stored_context)
    elapsed = int((time.monotonic() - started) * 1000)
    if "--save-scores" in argv:
        with open(argv[argv.index("--save-scores") + 1], "w", encoding="utf-8") as f:
            for row in scored:
                f.write(json.dumps(row) + "\n")

    split = load_split(rows, resplit="--resplit" in argv)
    try:
        train, test = apply_split(scored, split)
    except ValueError as error:
        print(f"run.py: {error}", file=sys.stderr)
        return 2
    ev = evaluate_methods(train, test)
    positives = [r for r in scored if r["label"]]
    candidate_recall = sum(1 for r in positives if r["candidate"]) / len(positives) if positives else 0

    if as_json:
        preds, actual = ev["predictions"]["test"]
        point, lo, hi = paired_bootstrap(preds[f"model at {vc.DEFAULT_THRESHOLD}"], preds[f"pattern precision >= {PRECISION_RULE}"], actual)
        print(json.dumps({
            "splits": ev["splits"],
            "blend": ev["blend"],
            "ranking": ev["ranking"],
            "patternTable": pattern_table(scored, ev["precision"]),
            "modelLiftOverRuleTestF1": {"point": point, "lo": lo, "hi": hi},
            "sentences": len(scored),
            "positives": len(positives),
            "prefilterRecall": round(candidate_recall, 3),
            "elapsedMs": elapsed,
            "model": vc.DEFAULT_MODEL,
            "rowsFromSource": sum(1 for r in scored if r["fromSource"]),
        }, indent=2))
        return 0

    rebuilt = sum(1 for r in scored if r["fromSource"])
    print(f"context: {rebuilt} of {len(scored)} rows rebuilt from their pinned source, {len(scored) - rebuilt} use stored context")
    print(f"{len(scored)} sentences: {len(positives)} violations ({len(positives)/len(scored):.1%}); "
          f"phrase pass reaches {candidate_recall:.0%} of them ({elapsed} ms)")
    print(f"split: by source file, seed {split['seed']}, from {os.path.relpath(SPLIT_PATH)}")
    print_tables(train, test, ev, scored)
    if sweep:
        print_sweep(scored, threshold)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
