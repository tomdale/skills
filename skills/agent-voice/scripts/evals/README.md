# `voicecheck` evaluation suite

Three JSONL datasets test `voicecheck` against `skills/agent-voice/SKILL.md`.

| File | Rows | Role |
| --- | ---: | --- |
| `fixtures.jsonl` | 115 | Zero-leakage unit fixtures across all 11 categories, hard negatives, headings, table cells, and context-dependent rules (`voicecheck --selftest`). |
| `corpus.jsonl` | 687 | Development and calibration set sampled from 12 personal and 7 external open-source repositories, capped at 8 rows per file. |
| `heldout.jsonl` | 69 | Frozen, file-disjoint test split (70% external open-source docs across 8 repositories) for final generalization checks (`evals/run.py --heldout`). |

## Running evaluations

```sh
# Fixture self-test (fails on any missed violation or clean false positive)
../voicecheck --selftest

# Development corpus threshold sweep + per-category macro recall
./run.py

# Frozen held-out split
./run.py --heldout --threshold 0.6
```

Each row in `corpus.jsonl` and `heldout.jsonl` pins a public GitHub commit URL with a `#L<line>` anchor. `run.py` caches the raw file under `~/.cache/voicecheck/corpus-sources` and scores the exact unit and Markdown context `voicecheck` builds at that line.

## Labeling rules

Label every sentence against `skills/agent-voice/SKILL.md` using the full Markdown context around its `#L<line>` anchor:

1. **One category per positive (`label: 1`)**: assign the primary defect from the 11 `voicecheck` categories (`ai-tic`, `missing-actor`, `state-verb`, `ownership`, `intent`, `writer`, `contrast`, `verdict`, `furniture`, `emphasis`, `minimizer`). Clean rows (`label: 0`) use `category: "none"`.
2. **Passive voice vs. static attributes**: flag actorless passives where a program, check, or person performs a step, including clunky `"No X is Y"` constructions (`"No BB source is vendored."`). Mark clean when the sentence names the actor (`"by X"`), when the reader or user is the actor, when counting run results, or when stating a static attribute (`"Only port 8080 is exposed."`, `"The journal is keyed to the session that wrote it."`).
3. **State verbs vs. plain `keeps`**: flag `stays`, `remains`, and `retains` used in place of component behavior. Mark clean for plain `keeps`, list-membership rules (`"threads stay in Recent"`), and imperatives (`"Stay read-only"`).
4. **Contrasts (`rather than`, `instead of`, `X, not Y`)**: flag descriptive contrasts that preempt an unraised objection. Mark clean for security or scope boundaries (`"Role instructions guide behavior, not filesystem permissions."`), routing rules, measured differences, and imperative instructions telling the reader what to do instead of a mistake.
5. **Document furniture vs. document job**: flag section-level tours (`"This section describes..."`), unrequested draft bylines, unpinned branch/month claims, restated proposal status inside a labeled RFC, and unquoted prose middle-dot chains. Mark clean for whole-document job statements (`"This README is a user guide."`), audience routing, pinned versions, tracking-item status entries, math dots, and quoted UI button labels.
6. **Evidence framing**: flag `"evidence"`, `"observed"`, `"finding"`, `"inferred"`, `"proved"`, `"certainty"`, and `"corroborate"` in prose, even alongside a filename such as `evidence.json`.
7. **Zero prompt leakage and public provenance**: keep every example in `voicecheck`'s prompt independent of `fixtures.jsonl`, `corpus.jsonl`, and `heldout.jsonl`. Cap every source file at 8 rows, keep `heldout.jsonl` strictly disjoint from `corpus.jsonl` and `fixtures.jsonl`, and exclude private context, secrets, and session or thread identifiers.
