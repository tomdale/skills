#!/usr/bin/env python3
"""Regenerate voicecheck's pattern priors and blend from the train split.

    ./priors.py --scores F          # print the generated block
    ./priors.py --scores F --write  # replace the block inside ../voicecheck

F is a per-row score file from `./run.py --save-scores F`. Only train rows of
the stored by-file split (split.json) are read, so the shipped constants never
see a test document.

A pattern's prior is its train precision: the share of train candidates that
matched it and are violations. A pattern with few train hits is pulled toward
the train candidate base rate by PRIOR_STRENGTH pseudo-observations at that
rate:

    prior = (violations + PRIOR_STRENGTH * base) / (hits + PRIOR_STRENGTH)

With no hits the prior is the base rate; with many hits it approaches the raw
precision. A strength of 2 lets a single hit move a pattern about a third of
the way from the base rate, so one lucky or unlucky sentence cannot put a
pattern at 0 or 1. voicecheck gives a pattern it does not list the base rate,
which is the same value.

The ranking weight is the w in `w * model score + (1 - w) * prior` that
maximizes average precision over train candidates, with each candidate's
prior computed from the other train files; ties go to the larger w.

The prior ranks findings and does not decide them. Blending it into the flag
decision (evals/run.py reports that rule) lowered fixture recall, because the
fixtures hold contrast violations and the corpus has almost none, so the corpus
gives contrast patterns a low precision.
"""

from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "voicecheck")
BEGIN = "# BEGIN GENERATED PRIORS"
END = "# END GENERATED PRIORS"
PRIOR_STRENGTH = 2
RANK_WEIGHTS = tuple(w / 10 for w in range(0, 11))


def candidate_base_rate(train):
    """Violation share among train rows the phrase pass selected."""
    candidates = [r for r in train if r["candidate"]]
    return sum(1 for r in candidates if r["label"]) / len(candidates) if candidates else 0.0


def smoothed_priors(train, names, strength=PRIOR_STRENGTH):
    """{pattern: prior} for every name in `names`, from train candidates only.

    A row counts toward each pattern it matched. A pattern with no hits gets
    the base rate.
    """
    base = candidate_base_rate(train)
    hits = dict.fromkeys(names, 0)
    violations = dict.fromkeys(names, 0)
    for row in train:
        if not row["candidate"]:
            continue
        for name in row["matched"]:
            if name in hits:
                hits[name] += 1
                violations[name] += 1 if row["label"] else 0
    return {n: (violations[n] + strength * base) / (hits[n] + strength) for n in names}


def average_precision(keys, labels):
    """Average precision of ranking items by descending key.

    The mean, over the positives, of the precision at each positive's rank.
    Equal keys keep their input order, which a caller can make label-blind.
    """
    order = sorted(range(len(keys)), key=lambda i: -keys[i])
    seen = hits = 0
    total = 0.0
    for i in order:
        seen += 1
        if labels[i]:
            hits += 1
            total += hits / seen
    return total / hits if hits else 0.0


def blended_key(row, priors, base, weight):
    prior = max((priors.get(m, base) for m in row["matched"]), default=base)
    return weight * row["score"] + (1 - weight) * prior


def fit_rank_weight(train, names, strength=PRIOR_STRENGTH):
    """The ranking weight with the best train average precision over candidates.

    Each candidate is keyed with priors computed from the train rows of the
    other source files. Priors built from a row's own file would reward trusting
    the prior more than a new document justifies.
    """
    def file_of(row):
        return (row.get("source") or "").split("#")[0]

    files = sorted({file_of(r) for r in train})
    keyed = []
    for name in files:
        rest = [r for r in train if file_of(r) != name]
        priors, base = smoothed_priors(rest, names, strength), candidate_base_rate(rest)
        keyed += [(r, priors, base) for r in train if file_of(r) == name and r["candidate"]]
    labels = [bool(r["label"]) for r, _, _ in keyed]

    def quality(weight):
        keys = [blended_key(r, priors, base, weight) for r, priors, base in keyed]
        return round(average_precision(keys, labels), 12)

    return max(RANK_WEIGHTS, key=lambda w: (quality(w), w))


def render(priors, base, weight):
    lines = [
        f"{BEGIN} (regenerate with: evals/priors.py --scores FILE --write)",
        "# Train-split pattern precision, smoothed toward the base rate; see evals/priors.py.",
        f"PRIOR_BASE_RATE = {base:.2f}",
        f"RANK_WEIGHT = {weight:.1f}",
        "PRIORS = {",
    ]
    lines += [f'    "{name}": {value:.2f},' for name, value in priors.items()]
    lines += ["}", END]
    return "\n".join(lines)


def replace_block(source, block):
    pattern = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
    if not pattern.search(source):
        raise ValueError(f"{BEGIN} ... {END} not found")
    return pattern.sub(lambda _: block, source, count=1)


def generate(train, names):
    """The generated block for these train rows and pattern names."""
    base = candidate_base_rate(train)
    priors = smoothed_priors(train, names)
    return render(priors, base, fit_rank_weight(train, names))


def main(argv):
    if "--scores" not in argv:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("usage: priors.py --scores FILE [--write]", file=sys.stderr)
        return 2
    import run
    with open(argv[argv.index("--scores") + 1], encoding="utf-8") as f:
        scored = [json.loads(line) for line in f if line.strip()]
    train, _ = run.apply_split(scored, run.load_split(scored))
    block = generate(train, [name for name, _, _ in run.vc.PATTERNS])
    if "--write" not in argv:
        print(block)
        return 0
    with open(TOOL, encoding="utf-8") as f:
        source = f.read()
    with open(TOOL, "w", encoding="utf-8") as f:
        f.write(replace_block(source, block))
    print(f"wrote {TOOL}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
