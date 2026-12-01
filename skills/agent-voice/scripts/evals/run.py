#!/usr/bin/env python3
"""Score voicecheck against labeled public Markdown corpora.

The development corpus (`corpus.jsonl`) holds single sentences sampled from
public Markdown documents across personal and external open-source repositories,
capped at eight rows per file and labeled against `SKILL.md` (with category and
block-kind tags). `heldout.jsonl` is a frozen, file-disjoint test split reserved
for final generalization checks.

Every sentence reaches the decision model; a finding requires a score at or
above the threshold and a named problem category. Each row's source URL pins a
file at a commit and `#L<line>` anchor. The evaluator downloads that file once
into ~/.cache/voicecheck/corpus-sources and sends the model the exact unit and
context voicecheck itself would build from it.

    ./run.py                   # sweep thresholds on dev corpus
    ./run.py --heldout         # evaluate frozen held-out split
    ./run.py --threshold 0.6
    ./run.py --json
    ./run.py --stored-context  # use each row's stored context instead
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import sys
import time
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "voicecheck")
vc = SourceFileLoader("voicecheck_tool", TOOL).load_module()

SWEEP = (0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8)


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


def tool_units(row, documents):
    """The sentences voicecheck would score for this row, with the context it would send.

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
            {"sentence": sentence, "context": context}
            for _, sentence, _, context in candidates
            if _norm(sentence) == wanted
        ]
        if exact:
            return exact[:1], True
        grouped: dict[tuple[int, str], list[dict]] = {}
        for start, sentence, block, context in candidates:
            ns = _norm(sentence)
            if ns and ns in wanted and (anchor is not None or wanted[:60] in _norm(block)):
                grouped.setdefault((start, block), []).append({"sentence": sentence, "context": context})
        for (_, block), block_units in grouped.items():
            joined = " ".join(_norm(u["sentence"]) for u in block_units)
            if joined == wanted or wanted[:60] in _norm(block):
                return block_units, True
    return [{"sentence": row["sentence"], "context": row.get("context", "")}], False


def score_corpus(rows, key, stored_context=False):
    documents = {}
    if not stored_context:
        for source in {r.get("source", "").split("#")[0] for r in rows}:
            text = fetch_source(source)
            if text is not None:
                documents[source] = text
    expanded = [tool_units(row, documents) for row in rows]
    items = [
        {"offset": i, "line": i + 1, "sentence": unit["sentence"], "context": unit["context"]}
        for i, unit in enumerate(u for units, _ in expanded for u in units)
    ]
    answers, _, errors = vc.score_items(items, vc.DEFAULT_MODEL, key, timeout=90)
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
    return scored


def confusion(scored, threshold, *, classified_only=True):
    tp = fp = fn = tn = 0
    wrong = []
    for row in scored:
        if classified_only:
            predicted = bool(row["classified"]) and row["score"] >= threshold
        else:
            predicted = row["rawScore"] >= threshold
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


def per_category_recall(scored, threshold):
    """Compute recall per positive category and macro-averaged category recall."""
    by_cat: dict[str, dict[str, int]] = {}
    for row in scored:
        if not row.get("label"):
            continue
        cat = row.get("category") or "unknown"
        bucket = by_cat.setdefault(cat, {"total": 0, "caught": 0, "exact": 0})
        bucket["total"] += 1
        predicted = bool(row["classified"]) and row["score"] >= threshold
        if predicted:
            bucket["caught"] += 1
            if row["family"] == cat:
                bucket["exact"] += 1
    out = {}
    for cat, stats in sorted(by_cat.items()):
        total = stats["total"]
        out[cat] = {
            "total": total,
            "caught": stats["caught"],
            "exact": stats["exact"],
            "recall": stats["caught"] / total if total else 0.0,
            "exactMatch": stats["exact"] / stats["caught"] if stats["caught"] else 0.0,
        }
    macro = sum(v["recall"] for v in out.values()) / len(out) if out else 0.0
    return out, macro


def main(argv):
    as_json = "--json" in argv
    threshold = None
    if "--threshold" in argv:
        threshold = float(argv[argv.index("--threshold") + 1])
    path = os.path.join(HERE, "heldout.jsonl" if "--heldout" in argv else "corpus.jsonl")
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
    strata = sorted({r.get("stratum", "all") for r in rows})
    key = os.environ.get("AI_GATEWAY_API_KEY", "").strip()
    if not key:
        print("run.py: needs AI_GATEWAY_API_KEY", file=sys.stderr)
        return 2

    started = time.monotonic()
    scored = score_corpus(rows, key, stored_context)
    elapsed = int((time.monotonic() - started) * 1000)

    thresholds = [threshold] if threshold is not None else list(SWEEP)
    results = [confusion(scored, t, classified_only=True)[0] for t in thresholds]
    raw_results = [confusion(scored, t, classified_only=False)[0] for t in thresholds]
    best = max(results, key=lambda r: (r["f1"], r["precision"]))["threshold"]
    positives = [r for r in scored if r["label"]]
    negatives = [r for r in scored if not r["label"]]
    mean_pos = sum(r["rawScore"] for r in positives) / len(positives) if positives else 0
    mean_neg = sum(r["rawScore"] for r in negatives) / len(negatives) if negatives else 0
    eval_threshold = threshold if threshold is not None else vc.DEFAULT_THRESHOLD
    cat_stats, macro_recall = per_category_recall(scored, eval_threshold)

    if as_json:
        print(json.dumps({
            "sweep": results,
            "rawSweep": raw_results,
            "best": best,
            "sentences": len(scored),
            "positives": len(positives),
            "negatives": len(negatives),
            "meanScorePositives": round(mean_pos, 3),
            "meanScoreNegatives": round(mean_neg, 3),
            "macroCategoryRecall": round(macro_recall, 4),
            "perCategory": cat_stats,
            "elapsedMs": elapsed,
            "model": vc.DEFAULT_MODEL,
            "rowsFromSource": sum(1 for r in scored if r["fromSource"]),
        }, indent=2))
        return 0

    rebuilt = sum(1 for r in scored if r["fromSource"])
    print(f"context: {rebuilt} of {len(scored)} rows rebuilt from their pinned source, {len(scored) - rebuilt} use stored context")
    print(f"{len(scored)} sentences: {len(positives)} violations ({len(positives)/len(scored):.1%}), {len(negatives)} clean")
    print(f"decision mean raw score {mean_pos:.2f} on violations and {mean_neg:.2f} on clean ({elapsed} ms)\n")

    print("Classified-only (requires a named problem category):")
    print(f"{'thr':>5} {'prec':>6} {'rec':>6} {'F1':>6} {'acc':>6}   tp  fp  fn  tn")
    for result in results:
        mark = " <-" if result["threshold"] == best else ""
        print(f"{result['threshold']:5.2f} {result['precision']:6.2f} {result['recall']:6.2f} "
              f"{result['f1']:6.2f} {result['accuracy']:6.2f}  {result['tp']:3} {result['fp']:3} "
              f"{result['fn']:3} {result['tn']:3}{mark}")

    print("\nAll scores (including unclassified):")
    print(f"{'thr':>5} {'prec':>6} {'rec':>6} {'F1':>6} {'acc':>6}   tp  fp  fn  tn")
    for result in raw_results:
        print(f"{result['threshold']:5.2f} {result['precision']:6.2f} {result['recall']:6.2f} "
              f"{result['f1']:6.2f} {result['accuracy']:6.2f}  {result['tp']:3} {result['fp']:3} "
              f"{result['fn']:3} {result['tn']:3}")

    if cat_stats:
        print(f"\nper-category recall at {eval_threshold:.2f} (macro recall {macro_recall:.2f}):")
        for cat, stats in cat_stats.items():
            print(f"  {cat:14} {stats['caught']:2}/{stats['total']:2} ({stats['recall']:.2f})  exact-cat {stats['exact']:2}/{stats['caught']:2}")

    print(f"\nat {eval_threshold:.2f} (classified-only), per stratum:")
    for stratum in strata:
        group = [r for r in scored if r.get("stratum", "all") == stratum]
        result, _ = confusion(group, eval_threshold, classified_only=True)
        print(f"  {stratum:28} tp {result['tp']:2} fp {result['fp']:2} fn {result['fn']:2} "
              f"| precision {result['precision']:.2f} recall {result['recall']:.2f}")

    chosen = [r for r in results if r["threshold"] == (threshold if threshold is not None else best)][0]
    _, wrong = confusion(scored, chosen["threshold"], classified_only=True)
    if wrong:
        print(f"\nmistakes at {chosen['threshold']:.2f} (showing up to 30):")
        for kind, row in wrong[:30]:
            print(f"  {kind:14} score={row['score']:.2f} raw={row['rawScore']:.2f} cat={row['family']:13}  {row['sentence'][:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
