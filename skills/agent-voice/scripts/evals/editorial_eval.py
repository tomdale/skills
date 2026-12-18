#!/usr/bin/env python3
"""Evaluate voicecheck's whole-document editorial pass (`editorial:*`).

Runs `voicecheck.check_editorial()` across multi-paragraph Markdown fixtures in
`editorial_fixtures.jsonl`, covering all seven editorial categories plus clean
hard-negative control documents. Computes overall and per-category precision,
recall, F1, line-localization accuracy, and clean-document false-positive rate.

    ./editorial_eval.py
    ./editorial_eval.py --json
    ./editorial_eval.py --save-baseline /tmp/editorial-base.json
    ./editorial_eval.py --compare /tmp/editorial-base.json --min-f1 0.75
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import SourceFileLoader
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "voicecheck")
vc = SourceFileLoader("voicecheck_tool", TOOL).load_module()

DEFAULT_FIXTURES = os.path.join(HERE, "editorial_fixtures.jsonl")
DEFAULT_LINE_TOLERANCE = 3


def _strip_prefix(category: str) -> str:
    return category[len("editorial:") :] if category.startswith("editorial:") else category


def match_document_findings(
    expected: list[dict],
    predicted: list[dict],
    *,
    line_tolerance: int = DEFAULT_LINE_TOLERANCE,
) -> dict:
    """Greedy 1-to-1 matching between predicted and expected editorial items.

    Matches require the same editorial category and a predicted line within
    `[lineStart - line_tolerance, lineEnd + line_tolerance]`. Exact-range hits
    are preferred over tolerance-band hits.
    """
    used_pred: set[int] = set()
    used_exp: set[int] = set()
    matches: list[dict] = []

    candidates = []
    for ei, exp in enumerate(expected):
        e_cat = _strip_prefix(exp["category"])
        lo = int(exp["lineStart"])
        hi = int(exp["lineEnd"])
        for pi, pred in enumerate(predicted):
            p_cat = _strip_prefix(pred.get("category", ""))
            p_line = int(pred.get("line", 0))
            if p_cat != e_cat:
                continue
            if lo <= p_line <= hi:
                dist = 0
            elif p_line < lo:
                dist = lo - p_line
            else:
                dist = p_line - hi
            if dist <= line_tolerance:
                candidates.append((dist, ei, pi))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    for dist, ei, pi in candidates:
        if ei in used_exp or pi in used_pred:
            continue
        used_exp.add(ei)
        used_pred.add(pi)
        matches.append({
            "expected": expected[ei],
            "predicted": predicted[pi],
            "exactLine": dist == 0,
            "lineDistance": dist,
        })

    missed = [expected[i] for i in range(len(expected)) if i not in used_exp]
    extra = [predicted[i] for i in range(len(predicted)) if i not in used_pred]
    return {
        "matches": matches,
        "missed": missed,
        "extra": extra,
        "tp": len(matches),
        "fn": len(missed),
        "fp": len(extra),
        "exactLineHits": sum(1 for m in matches if m["exactLine"]),
    }


def aggregate_editorial_metrics(doc_results: list[dict]) -> dict:
    """Compute overall and per-category precision/recall/F1 and clean-doc FPR."""
    tp = fp = fn = exact_line = 0
    clean_docs = 0
    clean_docs_flagged = 0
    clean_doc_fps = 0
    by_cat: dict[str, dict[str, int]] = {
        cat: {"tp": 0, "fp": 0, "fn": 0, "support": 0}
        for cat in vc.EDITORIAL_CATEGORIES
    }

    for res in doc_results:
        m = res["match"]
        tp += m["tp"]
        fp += m["fp"]
        fn += m["fn"]
        exact_line += m["exactLineHits"]
        if res["kind"] == "clean":
            clean_docs += 1
            if m["fp"] > 0:
                clean_docs_flagged += 1
                clean_doc_fps += m["fp"]
        for item in m["matches"]:
            cat = _strip_prefix(item["expected"]["category"])
            bucket = by_cat.setdefault(cat, {"tp": 0, "fp": 0, "fn": 0, "support": 0})
            bucket["tp"] += 1
            bucket["support"] += 1
        for item in m["missed"]:
            cat = _strip_prefix(item["category"])
            bucket = by_cat.setdefault(cat, {"tp": 0, "fp": 0, "fn": 0, "support": 0})
            bucket["fn"] += 1
            bucket["support"] += 1
        for item in m["extra"]:
            cat = _strip_prefix(item.get("category", "unknown"))
            bucket = by_cat.setdefault(cat, {"tp": 0, "fp": 0, "fn": 0, "support": 0})
            bucket["fp"] += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    per_category = {}
    for cat, counts in sorted(by_cat.items()):
        c_tp, c_fp, c_fn = counts["tp"], counts["fp"], counts["fn"]
        c_prec = c_tp / (c_tp + c_fp) if (c_tp + c_fp) else 0.0
        c_rec = c_tp / (c_tp + c_fn) if (c_tp + c_fn) else 0.0
        c_f1 = 2 * c_prec * c_rec / (c_prec + c_rec) if (c_prec + c_rec) else 0.0
        per_category[cat] = {
            "support": counts["support"],
            "tp": c_tp,
            "fp": c_fp,
            "fn": c_fn,
            "precision": round(c_prec, 4),
            "recall": round(c_rec, 4),
            "f1": round(c_f1, 4),
        }

    supported = [v for v in per_category.values() if v["support"] > 0]
    macro_f1 = sum(v["f1"] for v in supported) / len(supported) if supported else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "macroF1": round(macro_f1, 4),
        "exactLineRate": round(exact_line / tp, 4) if tp else 0.0,
        "cleanDocs": clean_docs,
        "cleanDocsFlagged": clean_docs_flagged,
        "cleanDocFpr": round(clean_docs_flagged / clean_docs, 4) if clean_docs else 0.0,
        "cleanDocFpCount": clean_doc_fps,
        "perCategory": per_category,
    }


def evaluate_fixtures(
    fixtures: list[dict],
    *,
    model: str,
    key: str,
    line_tolerance: int = DEFAULT_LINE_TOLERANCE,
    max_workers: int = 4,
) -> tuple[list[dict], float, list[str]]:
    def run_one(doc: dict):
        findings, cost, err = vc.check_editorial(
            [(f"{doc['id']}.md", doc["markdown"])],
            model,
            key,
            timeout=60.0,
        )
        return doc, findings, cost, err

    results: list[dict] = []
    total_cost = 0.0
    errors: list[str] = []
    workers = max(1, min(max_workers, len(fixtures)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for doc, findings, cost, err in pool.map(run_one, fixtures):
            total_cost += cost
            if err:
                errors.append(f"{doc['id']}: {err}")
                findings = []
            matched = match_document_findings(
                doc.get("expected") or [],
                findings,
                line_tolerance=line_tolerance,
            )
            results.append({
                "id": doc["id"],
                "kind": doc.get("kind", "positive"),
                "primaryCategory": doc.get("primaryCategory", "none"),
                "expectedCount": len(doc.get("expected") or []),
                "predictedCount": len(findings),
                "predicted": findings,
                "match": matched,
                "error": err,
            })
    return results, total_cost, errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="editorial_eval.py",
        description="Evaluate voicecheck's whole-document editorial:* pass against annotated fixtures.",
    )
    parser.add_argument("--fixtures", default=DEFAULT_FIXTURES, help="Path to editorial fixtures JSONL.")
    parser.add_argument("--model", default=vc.DEFAULT_EDITORIAL_MODEL, help="Override editorial model ID.")
    parser.add_argument("--line-tolerance", type=int, default=DEFAULT_LINE_TOLERANCE, help="Allowed line offset for matching findings (default: 3).")
    parser.add_argument("--save-baseline", metavar="PATH", help="Save JSON report to PATH.")
    parser.add_argument("--compare", metavar="PATH", help="Compare F1 and clean-doc FPs against a saved baseline JSON.")
    parser.add_argument("--min-f1", type=float, default=None, help="Exit 1 if overall F1 falls below this threshold.")
    parser.add_argument("--max-clean-fp", type=int, default=None, help="Exit 1 if clean control documents produce more than this many FPs.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print machine-readable JSON output.")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    try:
        with open(args.fixtures, encoding="utf-8") as f:
            fixtures = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError) as error:
        print(f"editorial_eval.py: cannot read fixtures ({error})", file=sys.stderr)
        return 2
    if not fixtures:
        print("editorial_eval.py: fixtures file is empty", file=sys.stderr)
        return 2

    baseline = None
    if args.compare:
        try:
            with open(args.compare, encoding="utf-8") as bf:
                baseline = json.load(bf)
        except (OSError, ValueError) as error:
            print(f"editorial_eval.py: cannot read baseline ({error})", file=sys.stderr)
            return 2

    key = os.environ.get("AI_GATEWAY_API_KEY", "").strip()
    if not key:
        print("editorial_eval.py: needs AI_GATEWAY_API_KEY", file=sys.stderr)
        return 2

    started = time.monotonic()
    doc_results, total_cost, errors = evaluate_fixtures(
        fixtures,
        model=args.model,
        key=key,
        line_tolerance=args.line_tolerance,
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    if errors:
        print(f"editorial_eval.py: editorial request errors ({errors[0]})", file=sys.stderr)
        return 2

    metrics = aggregate_editorial_metrics(doc_results)
    comparison = None
    if baseline is not None:
        base_m = baseline.get("metrics") or {}
        comparison = {
            "baselineF1": base_m.get("f1", 0.0),
            "currentF1": metrics["f1"],
            "deltaF1": round(metrics["f1"] - float(base_m.get("f1", 0.0)), 4),
            "deltaPrecision": round(metrics["precision"] - float(base_m.get("precision", 0.0)), 4),
            "deltaRecall": round(metrics["recall"] - float(base_m.get("recall", 0.0)), 4),
            "deltaCleanDocFpCount": metrics["cleanDocFpCount"] - int(base_m.get("cleanDocFpCount", 0)),
        }

    gate_failures = []
    if args.min_f1 is not None and metrics["f1"] < args.min_f1:
        gate_failures.append(f"F1 {metrics['f1']:.4f} < min-f1 {args.min_f1:.4f}")
    if args.max_clean_fp is not None and metrics["cleanDocFpCount"] > args.max_clean_fp:
        gate_failures.append(
            f"clean-doc FPs {metrics['cleanDocFpCount']} > max-clean-fp {args.max_clean_fp}"
        )

    payload = {
        "documents": len(doc_results),
        "model": args.model,
        "lineTolerance": args.line_tolerance,
        "elapsedMs": elapsed_ms,
        "costUsd": round(total_cost, 6),
        "metrics": metrics,
        "comparison": comparison,
        "gates": {"passed": not gate_failures, "failures": gate_failures},
        "results": [
            {
                "id": r["id"],
                "kind": r["kind"],
                "primaryCategory": r["primaryCategory"],
                "tp": r["match"]["tp"],
                "fp": r["match"]["fp"],
                "fn": r["match"]["fn"],
                "missed": r["match"]["missed"],
                "extra": [
                    {
                        "line": e["line"],
                        "category": e["category"],
                        "quote": e["sentence"],
                    }
                    for e in r["match"]["extra"]
                ],
            }
            for r in doc_results
        ],
    }

    if args.save_baseline:
        os.makedirs(os.path.dirname(os.path.abspath(args.save_baseline)), exist_ok=True)
        with open(args.save_baseline, "w", encoding="utf-8") as bf:
            json.dump(payload, bf, indent=2)

    if args.as_json:
        print(json.dumps(payload, indent=2))
        return 0 if not gate_failures else 1

    print(
        f"editorial pass ({len(doc_results)} docs, {args.model}, {elapsed_ms} ms, ${total_cost:.4f}): "
        f"prec {metrics['precision']:.2f} rec {metrics['recall']:.2f} F1 {metrics['f1']:.2f} "
        f"(macro-F1 {metrics['macroF1']:.2f}, exact-line {metrics['exactLineRate']:.0%})"
    )
    print(
        f"clean controls: {metrics['cleanDocsFlagged']}/{metrics['cleanDocs']} docs flagged "
        f"(FPR {metrics['cleanDocFpr']:.0%}, {metrics['cleanDocFpCount']} total FPs)\n"
    )
    print(f"  {'category':22} {'sup':>3} {'tp':>3} {'fp':>3} {'fn':>3} {'prec':>6} {'rec':>6} {'F1':>6}")
    for cat, st in metrics["perCategory"].items():
        print(
            f"  {cat:22} {st['support']:3} {st['tp']:3} {st['fp']:3} {st['fn']:3} "
            f"{st['precision']:6.2f} {st['recall']:6.2f} {st['f1']:6.2f}"
        )

    if comparison is not None:
        print(
            f"\nbaseline comparison: F1 {comparison['baselineF1']:.4f} -> {comparison['currentF1']:.4f} "
            f"(deltaF1 {comparison['deltaF1']:+.4f}, deltaCleanFP {comparison['deltaCleanDocFpCount']:+d})"
        )

    misses_and_fps = [r for r in payload["results"] if r["fn"] or r["fp"]]
    if misses_and_fps:
        print("\ndocuments with misses or extra flags:")
        for r in misses_and_fps:
            print(f"  {r['id']} ({r['kind']}): tp={r['tp']} fp={r['fp']} fn={r['fn']}")
            for m in r["missed"]:
                print(f"    miss   L{m['lineStart']}-{m['lineEnd']} {m['category']}: {m['why']}")
            for e in r["extra"]:
                print(f"    extra  L{e['line']} {e['category']}: {e['quote'][:90]}")

    if gate_failures:
        print("\nGATE FAILED:")
        for msg in gate_failures:
            print(f"  - {msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
