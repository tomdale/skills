#!/usr/bin/env python3
"""Unified tiered evaluation runner for agent-voice / voicecheck.

Tiers:
  fast       Deterministic unit tests + dataset provenance & leakage checks ($0, <1s)
  smoke      fast + voicecheck --selftest (exact-category fixture gate)
  editorial  Whole-document editorial:* evaluation (editorial_eval.py)
  dev        smoke + corpus.jsonl evaluation + editorial_eval.py
  heldout    Frozen balanced heldout.jsonl evaluation at shipped threshold
  judge      Judge calibration against anchored reference drafts (--calibrate-judge)
  writing    End-to-end writing_eval.py across selected scenarios
  all        fast + smoke + dev + heldout + judge (full pre-release pyramid)

    ./suite.py --tier fast
    ./suite.py --tier smoke
    ./suite.py --tier dev
    ./suite.py --tier heldout --min-heldout-f1 0.80
    ./suite.py --tier all --json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPTS_DIR = os.path.dirname(HERE)
VOICECHECK = os.path.join(SCRIPTS_DIR, "voicecheck")
RUN_PY = os.path.join(HERE, "run.py")
EDITORIAL_PY = os.path.join(HERE, "editorial_eval.py")
WRITING_PY = os.path.join(HERE, "writing_eval.py")

TIER_STAGES: dict[str, list[str]] = {
    "fast": ["unit"],
    "smoke": ["unit", "selftest"],
    "editorial": ["editorial"],
    "dev": ["unit", "selftest", "corpus", "editorial"],
    "heldout": ["heldout"],
    "judge": ["judge"],
    "writing": ["writing"],
    "all": ["unit", "selftest", "corpus", "editorial", "heldout", "judge"],
}


def _run_cmd(cmd: list[str], *, cwd: str | None = None, timeout: int = 300) -> tuple[int, str, str, int]:
    started = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    return proc.returncode, proc.stdout, proc.stderr, elapsed_ms


def run_stage(stage: str, args: argparse.Namespace) -> dict:
    if stage == "unit":
        code, out, err, ms = _run_cmd(
            [sys.executable, "-m", "unittest", "-v", "test_voicecheck"],
            cwd=SCRIPTS_DIR,
            timeout=60,
        )
        combined = err + "\n" + out
        summary = "unit tests passed" if code == 0 else "unit tests failed"
        for line in reversed(combined.splitlines()):
            if line.startswith("Ran "):
                summary = line.strip()
                break
        return {
            "stage": "unit",
            "passed": code == 0,
            "exitCode": code,
            "elapsedMs": ms,
            "costUsd": 0.0,
            "summary": summary,
        }

    if stage == "selftest":
        code, out, err, ms = _run_cmd([VOICECHECK, "--selftest"], timeout=120)
        summary = "selftest failed"
        cost = 0.0
        for line in out.splitlines():
            if line.startswith("caught "):
                summary = line.strip()
                if "$" in line:
                    try:
                        cost = float(line.rsplit("$", 1)[1].strip())
                    except ValueError:
                        pass
                break
        return {
            "stage": "selftest",
            "passed": code == 0,
            "exitCode": code,
            "elapsedMs": ms,
            "costUsd": round(cost, 6),
            "summary": summary if code == 0 or summary != "selftest failed" else (err.strip() or summary),
        }

    if stage in ("corpus", "heldout"):
        cmd = [sys.executable, RUN_PY, "--json"]
        if stage == "heldout":
            cmd.append("--heldout")
            if args.min_heldout_f1 is not None:
                cmd.extend(["--min-f1", str(args.min_heldout_f1)])
        else:
            cmd.extend(["--threshold", str(args.threshold)])
            if args.min_dev_f1 is not None:
                cmd.extend(["--min-f1", str(args.min_dev_f1)])
        if args.stored_context:
            cmd.append("--stored-context")
        code, out, err, ms = _run_cmd(cmd, timeout=180)
        payload = None
        try:
            payload = json.loads(out)
        except ValueError:
            pass
        if payload:
            s = payload["summary"]
            ci = payload["bootstrap95"]["f1"]
            summary = (
                f"F1 {s['f1']:.2f} {ci} (prec {s['precision']:.2f}, rec {s['recall']:.2f}, "
                f"macro-F1 {payload['macroCategoryF1']:.2f}, PR-AUC {payload['rankMetrics']['prAuc']:.3f}, "
                f"ECE {payload['calibration']['ece']:.3f})"
            )
            cost = float(payload.get("costUsd") or 0.0)
        else:
            summary = (err or out).strip()[:160] or f"{stage} failed"
            cost = 0.0
        return {
            "stage": stage,
            "passed": code == 0,
            "exitCode": code,
            "elapsedMs": ms,
            "costUsd": round(cost, 6),
            "summary": summary,
            "data": payload,
        }

    if stage == "editorial":
        cmd = [sys.executable, EDITORIAL_PY, "--json"]
        if args.min_editorial_f1 is not None:
            cmd.extend(["--min-f1", str(args.min_editorial_f1)])
        if args.max_clean_fp is not None:
            cmd.extend(["--max-clean-fp", str(args.max_clean_fp)])
        code, out, err, ms = _run_cmd(cmd, timeout=180)
        payload = None
        try:
            payload = json.loads(out)
        except ValueError:
            pass
        if payload:
            m = payload["metrics"]
            summary = (
                f"F1 {m['f1']:.2f} (prec {m['precision']:.2f}, rec {m['recall']:.2f}, "
                f"macro-F1 {m['macroF1']:.2f}, clean-FP {m['cleanDocFpCount']}/{m['cleanDocs']})"
            )
            cost = float(payload.get("costUsd") or 0.0)
        else:
            summary = (err or out).strip()[:160] or "editorial eval failed"
            cost = 0.0
        return {
            "stage": "editorial",
            "passed": code == 0,
            "exitCode": code,
            "elapsedMs": ms,
            "costUsd": round(cost, 6),
            "summary": summary,
            "data": payload,
        }

    if stage == "judge":
        cmd = [sys.executable, WRITING_PY, "--calibrate-judge", "--json"]
        code, out, err, ms = _run_cmd(cmd, timeout=300)
        payload = None
        try:
            payload = json.loads(out)
        except ValueError:
            pass
        if payload:
            scores = ", ".join(
                f"{a['id']}={a['grade']['overall_score']}/10"
                for a in payload.get("anchors") or []
            )
            summary = f"{len(payload.get('anchors') or [])} anchors ({scores})"
            cost = float(payload.get("costUsd") or 0.0)
        else:
            summary = (err or out).strip()[:160] or "judge calibration failed"
            cost = 0.0
        return {
            "stage": "judge",
            "passed": code == 0,
            "exitCode": code,
            "elapsedMs": ms,
            "costUsd": round(cost, 6),
            "summary": summary,
            "data": payload,
        }

    if stage == "writing":
        scenarios = args.scenarios or ["pr-description", "webhook-dispatcher"]
        sub_reports = []
        total_ms = 0
        total_cost = 0.0
        all_ok = True
        parts = []
        for sc in scenarios:
            code, out, err, ms = _run_cmd(
                [sys.executable, WRITING_PY, "--scenario", sc, "--json"],
                timeout=360,
            )
            total_ms += ms
            payload = None
            try:
                payload = json.loads(out)
            except ValueError:
                pass
            if code != 0:
                all_ok = False
            if payload:
                total_cost += float(payload["writer"].get("costUsd") or 0.0) + float(
                    payload["grader"].get("costUsd") or 0.0
                )
                parts.append(f"{sc}={payload['grade']['overall_score']}/10")
                sub_reports.append(payload)
            else:
                parts.append(f"{sc}=ERR")
        return {
            "stage": "writing",
            "passed": all_ok,
            "exitCode": 0 if all_ok else 1,
            "elapsedMs": total_ms,
            "costUsd": round(total_cost, 6),
            "summary": ", ".join(parts),
            "data": sub_reports,
        }

    raise ValueError(f"unknown stage: {stage}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="suite.py",
        description="Unified tiered evaluation runner for agent-voice / voicecheck.",
    )
    parser.add_argument(
        "--tier",
        choices=sorted(TIER_STAGES),
        default="smoke",
        help="Evaluation tier to execute (default: smoke).",
    )
    parser.add_argument("--threshold", type=float, default=0.60, help="Threshold for corpus.jsonl evaluation (default: 0.60).")
    parser.add_argument("--stored-context", action="store_true", help="Pass --stored-context to run.py.")
    parser.add_argument("--min-dev-f1", type=float, default=None, help="Gate corpus.jsonl F1.")
    parser.add_argument("--min-heldout-f1", type=float, default=None, help="Gate heldout.jsonl F1.")
    parser.add_argument("--min-editorial-f1", type=float, default=None, help="Gate editorial_eval.py F1.")
    parser.add_argument("--max-clean-fp", type=int, default=None, help="Gate editorial_eval.py clean-doc FPs.")
    parser.add_argument("--scenario", action="append", dest="scenarios", help="Scenario(s) for --tier writing.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print machine-readable JSON summary.")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    stages = TIER_STAGES[args.tier]
    started = time.monotonic()
    results = [run_stage(stage, args) for stage in stages]
    elapsed_ms = int((time.monotonic() - started) * 1000)
    total_cost = round(sum(float(r.get("costUsd") or 0.0) for r in results), 6)
    passed = all(r["passed"] for r in results)

    report = {
        "tier": args.tier,
        "passed": passed,
        "elapsedMs": elapsed_ms,
        "costUsd": total_cost,
        "stages": [
            {k: v for k, v in r.items() if k != "data"}
            for r in results
        ],
    }

    if args.as_json:
        print(json.dumps(report, indent=2))
        return 0 if passed else 1

    status = "PASS" if passed else "FAIL"
    print(f"{status}  voicecheck eval suite (tier={args.tier}, {elapsed_ms}ms, ${total_cost:.4f})\n")
    print(f"  {'stage':10} {'status':6} {'time':>8} {'cost':>8}  summary")
    for r in results:
        st = "PASS" if r["passed"] else "FAIL"
        t_str = f"{r['elapsedMs']}ms" if r["elapsedMs"] < 1000 else f"{r['elapsedMs'] / 1000:.1f}s"
        c_str = f"${r['costUsd']:.4f}"
        print(f"  {r['stage']:10} {st:6} {t_str:>8} {c_str:>8}  {r['summary']}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
