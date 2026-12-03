# `voicecheck` evaluation suite

Three JSONL datasets test `voicecheck` against `skills/agent-voice/SKILL.md`.

| File | Rows | Role |
| --- | ---: | --- |
| `fixtures.jsonl` | 114 | Zero-leakage unit fixtures across all 9 automated categories, hard negatives, headings, and table cells (`voicecheck --selftest`). |
| `corpus.jsonl` | 738 | Development and calibration set sampled from 12 personal repos, 7 external open-source repos, and 8 community BB/Pi plugin repos (READMEs, PRs, and issues), capped at 8 rows per file. |
| `heldout.jsonl` | 119 | Frozen, repo/file-disjoint test split (8 major OSS repos and 8 disjoint community BB/Pi plugin repos across READMEs, PRs, and issues) for final generalization checks (`evals/run.py --heldout`). |

## Running evaluations

```sh
# Fixture self-test (fails on any missed violation or clean false positive)
../voicecheck --selftest

# Development corpus threshold sweep + per-category macro recall
./run.py

# Frozen held-out split
./run.py --heldout --threshold 0.65
```

File rows in `corpus.jsonl` and `heldout.jsonl` pin a public GitHub commit URL with a `#L<line>` anchor; `run.py` caches the raw file under `~/.cache/voicecheck/corpus-sources` and scores the exact unit and Markdown context `voicecheck` builds at that line. Public GitHub PR and issue rows pin their canonical `/pull/<n>` or `/issues/<n>` URL and use the Markdown context captured when sampled.

## Labeling rules

Label every sentence against `skills/agent-voice/SKILL.md` and `voicecheck`'s nine automated categories using the full Markdown context around its source:

1. **One category per positive (`label: 1`)**: assign the primary defect from `voicecheck`'s nine categories (`ai-tic`, `missing-actor`, `state-verb`, `ownership`, `writer`, `furniture`, `minimizer`, `cadence`, `em-dash`). Clean rows (`label: 0`) use `category: "none"`. Drafting-only principles in `SKILL.md` (`contrast`, `verdict`, rhetorical `emphasis`) are not flagged by `voicecheck`.
2. **Passive voice vs. static attributes**: flag actorless passives where a program, check, or person performs a step, including clunky `"No X is Y"` constructions (`"No BB source is vendored."`). Mark clean when the sentence names the actor (`"by X"`), when the reader or user is the actor, when counting run results, or when stating a static attribute (`"Only port 8080 is exposed."`, `"The journal is keyed to the session that wrote it."`).
3. **State verbs vs. plain `keeps`**: flag `stays`, `remains`, and `retains` used in place of component behavior. Mark clean for plain `keeps`, list-membership rules (`"threads stay in Recent"`), and imperatives (`"Stay read-only"`).
4. **Clipped cadence (`cadence`)**: flag clipped singular rule-book prose in full sentences (`"A setting shows only while..., and a hidden setting keeps its value."`) over natural spoken phrasing. Mark clean for terse table cells, list fragments, and concise technical facts that sound natural aloud.
5. **Document furniture vs. document job**: flag section-level tours (`"This section describes..."`), unrequested draft bylines, unpinned branch/month claims, restated proposal status inside a labeled RFC, unquoted prose middle-dot chains, and empty count lead-ins (`"Two things:"`). Mark clean for whole-document job statements (`"This README is a user guide."`), audience routing, pinned versions, tracking-item status entries, math dots, quoted UI button labels, and counts of named facts.
6. **Writer framing**: flag `"evidence"`, `"observed"`, `"finding"`, `"inferred"`, `"proved"`, `"certainty"`, and `"corroborate"` in prose (even beside a filename such as `evidence.json`), candor grading, performed doubt, impression words (`actually`, `feels`, `genuinely`), importance openers (`It's worth noting`, `Importantly`, `Crucially`), and `deliberately`/`on purpose` ascribed to visual appearance.
7. **Em dashes (`em-dash`)**: flag em dashes (`—`) used inside a prose sentence to splice clauses or wrap parenthetical asides. Mark clean for list or definition label separators (`"Term — description"`, `"src/cli.ts — argument parsing"`), heading or table labels, quoted UI strings, and code spans.
8. **Zero prompt leakage and public provenance**: keep every example in `voicecheck`'s prompt independent of `fixtures.jsonl`, `corpus.jsonl`, and `heldout.jsonl`. Cap every source file at 8 rows, keep `heldout.jsonl` strictly disjoint from `corpus.jsonl` and `fixtures.jsonl`, and exclude private context, secrets, and session or thread identifiers.
