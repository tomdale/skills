# `voicecheck` evaluation suite

Five public JSONL datasets and a tiered runner test `voicecheck` and `skills/agent-voice/SKILL.md` end to end without reusing prompt examples.

| File | Size | Role |
| --- | ---: | --- |
| `fixtures.jsonl` | 132 rows | Zero-leakage unit fixtures across all 9 automated categories, bold lead-ins, code-span em dashes, hard negatives, headings, and table cells (`voicecheck --selftest`, exact-category gate). |
| `corpus.jsonl` | 745 rows | Development and calibration set sampled from 12 personal repos, 7 external open-source repos, and 8 community BB/Pi plugin repos (READMEs, PRs, and issues), capped at 8 rows per file. |
| `heldout.jsonl` | 167 rows | Balanced, repo/file-disjoint test split (`>= 5` positives for every automated category plus hard negatives across major OSS and community BB/Pi repos) evaluated at the shipped threshold (`evals/run.py --heldout`). |
| `editorial_fixtures.jsonl` | 18 docs | Multi-paragraph Markdown documents testing all 7 whole-document `editorial:*` categories plus 4 clean hard-negative control docs (`evals/editorial_eval.py`). |
| `judge_anchors.jsonl` | 4 drafts | Anchored reference drafts (`slop`, `mediocre`, 0-flag `anti-gaming` trap, `crisp-human`) validating monotonic rubric ordering and anti-gaming detection in `writing_eval.py --calibrate-judge`. |

## Running evaluations

```sh
# Unified tiered runner (fast | smoke | editorial | dev | heldout | judge | writing | all)
./suite.py --tier fast
./suite.py --tier smoke
./suite.py --tier dev
./suite.py --tier heldout --min-heldout-f1 0.80
./suite.py --tier all

# Individual scripts with baselines, paired comparisons, and regression gates
../voicecheck --selftest
./run.py --threshold 0.60 --save-baseline /tmp/dev-base.json
./run.py --compare /tmp/dev-base.json --max-drop 0.02
./run.py --heldout --repeats 3
./editorial_eval.py --min-f1 0.85 --max-clean-fp 0
./writing_eval.py --calibrate-judge
./writing_eval.py --scenario pr-description
./writing_eval.py --scenario webhook-dispatcher
./writing_eval.py --scenario cache-postmortem
./writing_eval.py --scenario queue-sharding-rfc
```

`run.py` mirrors production `voicecheck` (`check_em_dash` against raw Markdown blocks and `check_bold_lead` from `Lead-in: bold` context) and reports aggregate metrics, per-category precision/recall/F1, confusion matrices, PR-AUC, ROC-AUC, Brier score, Expected Calibration Error (ECE), deterministic 1,000-resample bootstrap 95% confidence intervals, repeat flip rates (`--repeats N`), and paired statistical diffs (`--compare` with paired bootstrap ΔF1 CI and exact McNemar p-values). `--heldout` evaluates at the shipped threshold (`0.60`) by default rather than sweeping on the test split.

`writing_eval.py` runs an isolated Pi writer agent (`vercel-ai-gateway/anthropic/claude-sonnet-5.5` by default) loaded only with this checkout's `agent-voice` skill to draft a technical document (`pr-description` pull request description, `webhook-dispatcher` design/rollout guide, `cache-postmortem` incident postmortem, `queue-sharding-rfc` architecture RFC, or a custom `--brief-file`), checks the finished draft with `voicecheck --json`, and then runs an isolated Pi grader agent (`vercel-ai-gateway/google/gemini-4-neon` with `--thinking high`) to grade how well the finished prose adheres to the spirit of `SKILL.md` on an anchored 1–10 scale, including whether it sounds natural rather than over-corrected to dodge linter rules. Pass `--calibrate-judge` to verify the grader's score bands, monotonic ordering, and anti-gaming sensitivity against `judge_anchors.jsonl`. The script saves `brief.md`, `draft.md`, `grade.json`, `voicecheck.json`, and `report.json` to a temporary directory (or `--out-dir`). Across all four built-in scenarios, `8/10` (`>= 21/25` dimensions) is the established regression baseline (both `Sonnet 5.5` and `Opus 5.5` writers score `8/10`, with remaining grader notes concentrated in isolated factual or precision edits rather than missing voice rules).

File rows in `corpus.jsonl` and `heldout.jsonl` pin a public GitHub commit URL with a `#L<line>` anchor; `run.py` caches the raw file under `~/.cache/voicecheck/corpus-sources` and scores the exact unit and Markdown context `voicecheck` builds at that line. Public GitHub PR and issue rows pin their canonical `/pull/<n>` or `/issues/<n>` URL and use the Markdown context captured when sampled.

## Labeling rules

Label every sentence against `skills/agent-voice/SKILL.md` and `voicecheck`'s nine automated categories using the full Markdown context around its source:

1. **One category per positive (`label: 1`) and promotion bar**: assign the primary defect from `voicecheck`'s nine categories (`ai-tic`, `missing-actor`, `state-verb`, `ownership`, `writer`, `furniture`, `minimizer`, `cadence`, `em-dash`). Clean rows (`label: 0`) use `category: "none"`. Drafting-only principles in `SKILL.md` (`contrast`, `verdict`, rhetorical `emphasis`) and low-precision literal words stay outside automated single-sentence scoring unless a pattern recurs across real drafts, carries unambiguous clean exceptions, and improves `corpus.jsonl` recall without regressing `heldout.jsonl` F1 or adding false positives in `fixtures.jsonl`.
2. **Passive voice vs. static attributes**: flag actorless passives where a program, check, or person performs a step, including clunky `"No X is Y"` constructions (`"No BB source is vendored."`). Mark clean when the sentence names the actor (`"by X"`), when the reader or user is the actor, when counting run results, or when stating a static attribute (`"Only port 8080 is exposed."`, `"The journal is keyed to the session that wrote it."`).
3. **State verbs vs. plain `keeps`**: flag `stays`, `remains`, and `retains` used in place of component behavior. Mark clean for plain `keeps`, list-membership rules (`"threads stay in Recent"`), and imperatives (`"Stay read-only"`).
4. **Clipped cadence (`cadence`)**: flag clipped singular rule-book prose in full sentences (`"A setting shows only while..., and a hidden setting keeps its value."`) over natural spoken phrasing. Mark clean for terse table cells, list fragments, and concise technical facts that sound natural aloud.
5. **Document furniture vs. document job**: flag section-level tours (`"This section describes..."`), unrequested draft bylines, unpinned branch/month claims, restated proposal status inside a labeled RFC, unquoted prose middle-dot chains, and empty count lead-ins (`"Two things:"`). Mark clean for whole-document job statements (`"This README is a user guide."`), audience routing, pinned versions, tracking-item status entries, math dots, quoted UI button labels, and counts of named facts.
6. **Writer framing**: flag `"evidence"`, `"observed"`, `"finding"`, `"inferred"`, `"proved"`, `"certainty"`, and `"corroborate"` in prose (even beside a filename such as `evidence.json`), candor grading, performed doubt, impression words (`actually`, `feels`, `genuinely`), importance openers (`It's worth noting`, `Importantly`, `Crucially`), and `deliberately`/`on purpose` ascribed to visual appearance.
7. **Em dashes (`em-dash`)**: flag em dashes (`—`) used inside a prose sentence to splice clauses or wrap parenthetical asides. Mark clean for list or definition label separators (`"Term — description"`, `"src/cli.ts — argument parsing"`), heading or table labels, quoted UI strings, and code spans.
8. **Zero prompt leakage and public provenance**: keep every example in `voicecheck`'s prompt independent of `fixtures.jsonl`, `corpus.jsonl`, and `heldout.jsonl`. Cap every source file at 8 rows, keep `heldout.jsonl` strictly disjoint from `corpus.jsonl` and `fixtures.jsonl`, and exclude private context, secrets, and session or thread identifiers.
