# agent-voice

A writing standard and sentence checker for coding agents.

Good technical writing sounds like the person who did the work explaining it to someone who needs it, using concrete subjects, plain verbs, and checkable facts to say what happened and what to do next.

Prompt instructions alone rarely hold up across a long draft, because coding agents slip back into their default phrasing. `agent-voice` pairs the writing rules and examples in [SKILL.md](SKILL.md) with `voicecheck`, a CLI that runs a fast System 1 decision model over every sentence via Vercel AI Gateway (`AI_GATEWAY_API_KEY`) and flags the lines that need another pass. Use it on READMEs, design docs, PR descriptions, commit messages, review notes, and agent instructions. If you don't configure a key or `voicecheck` can't run, agents still fall back to `SKILL.md` on its own, though they catch less.

```diff
- Finding: auto-repeat reads a stale position (observed).
+ The effect re-registers whenever the index changes (Queue.tsx:308–322).

- It is deliberately quieter than the card.
+ It uses a hairline rule and a faint tint, while the card has a border, a state color, and buttons.

- A stage nobody has reached yet says Not started rather than Blocked.
+ A stage nobody has reached says Not started.

- With Agent Automations, the pane gains Overview.
+ Agent Automations adds Overview to the pane.

- The launch is gated on approval.
+ A person approves the launch before it starts.
```

## Install

```sh
npx skills add tomdale/skills -s agent-voice
```

`voicecheck` runs on Python 3.9+ with no third-party dependencies and scores drafts through Vercel AI Gateway. Export a gateway key so agents can run it:

```sh
export AI_GATEWAY_API_KEY="your-key"
```

Coding agents invoke `scripts/voicecheck` directly from the installed skill directory, so they don't need it on `PATH`. If you also want bare `voicecheck` in your shell, symlink it onto your `PATH`:

```sh
ln -s ~/.agents/skills/agent-voice/scripts/voicecheck ~/.local/bin/voicecheck
```

<details>
<summary>Global install, full plugin, or manual symlink</summary>

```sh
# Global install for specific agents
npx skills add tomdale/skills -s agent-voice -g -a claude-code -a codex -a pi

# Claude Code (full tdx plugin)
/plugin marketplace add tomdale/skills
/plugin install tdx

# Codex (full tdx plugin)
codex plugin marketplace add tomdale/skills
codex plugin add tdx@skills

# Pi (full tdx plugin)
pi install git:github.com/tomdale/skills

# Manual symlink from a local clone
ln -s "$PWD/skills/agent-voice" ~/.agents/skills/agent-voice
```

</details>

## Usage

### Applying the skill automatically

When you have many skills installed, an agent may not load `agent-voice` on every README edit or commit message. Add a reminder to your global `AGENTS.md` or `CLAUDE.md` so the agent checks files and PRs while skipping `voicecheck` on chat replies:

```markdown
Before writing prose for a file or external artifact (docs, READMEs, PRs,
commits, or agent instructions), read the `agent-voice` skill and run its
`voicecheck` script on the draft. Skip `voicecheck` for in-session chat replies.
```

### Running `voicecheck`

```sh
# Check one or more files
voicecheck README.md docs/design.md

# Check only edited line ranges
voicecheck --lines 120-160 docs/design.md
voicecheck --lines 10-20,120-160 docs/design.md

# Sort by file and line, or include hints and the model ID
voicecheck --sort line draft.md
voicecheck -v draft.md

# Check piped text, such as a commit message
git log -1 --format=%B | voicecheck -

# Machine-readable output, quiet mode, editorial controls, or a different model
voicecheck --json draft.md
voicecheck --quiet draft.md
voicecheck --no-editorial draft.md
voicecheck --model openai/gpt-6-luna-decisions draft.md
```

`--lines` accepts `START-END`, `START-`, `:END`, or a single `LINE` on one file or stdin. Colons work in place of hyphens, and you can separate ranges with commas or repeat the flag.

When running inside a coding agent, `voicecheck` omits per-item hint lines to save context tokens. It checks `AI_AGENT`, `AGENT`, `PI_CODING_AGENT`, `CLAUDECODE`, `CODEX_THREAD_ID`, and similar environment variables; pass `-v` to include hints and the model ID, or set `AI_AGENT=0` to opt out.

Sample output:

```text
docs/design.md:3  ai-tic  1.00
  The launch is gated on approval.
  replace overused phrasing with a plain verb or named condition

docs/design.md:1  writer  0.99
  It is deliberately quieter than the card.
  drop writer framing, importance openers, or ascribed intent and state concrete facts

docs/design.md:5  cadence  0.82
  A control shows only while it affects the active mode, and a hidden control keeps its value.
  rewrite in natural spoken prose with plural subjects and everyday connectors

3 flagged (3 sentences, 574ms, $0.0004)
```

By default, `voicecheck` sorts results from highest to lowest probability; pass `--sort line` for file order. Each line number points to the start of its Markdown block, or to the exact row for a table cell. On a TTY without `NO_COLOR`, output uses bold locations, yellow categories, and dim metadata; piped output is plain text.

| Exit code | Meaning |
| --- | --- |
| `0` | Scored every sentence in range; none hit `0.60` with a category. |
| `1` | At least one sentence hit `0.60` with a category. |
| `2` | Bad flags or line range, unreadable input, missing `AI_GATEWAY_API_KEY`, or incomplete scoring. |

### Reviewing the output

Judge each flagged line against `SKILL.md`: keep factual bounds the reader needs, and rewrite lines that hide the actor or pad the claim. Then read the draft yourself for patterns a single-sentence check can't catch, such as repeated sentence shapes, stacked three-item lists, layout tours, or paragraphs opening with a fragment or `It is …`. Re-run `--lines` on the sections you edited.

## How `voicecheck` works

### Categories

`SKILL.md` covers the full standard, while `voicecheck` automates a narrower set of high-precision checks across two layers:

- **Single-sentence categories (9):** patterns identifiable from one sentence and its surrounding Markdown block with clear clean exceptions. Promote a new phrase or pattern into `voicecheck` only when it recurs across real drafts, has unambiguous clean exceptions, and improves `corpus.jsonl` recall without regressing `heldout.jsonl` F1 or adding false positives in `fixtures.jsonl`.
- **Whole-document editorial pass (`editorial:*`):** seven cross-sentence structural smells checked on full drafts of 12 or more sentences.
- **Drafting-only principles (`SKILL.md`):** context-dependent judgment such as contrasts (`X, not Y`, `rather than`), verdict openers, rhetorical emphasis (`always`, `never`, `only`), and mostly literal words whose defect sense is rare. Keeping these out of automated scoring protects precision.

| Category | What it catches | Example |
| --- | --- | --- |
| `ai-tic` | Overused synthetic verbs, jargon, and stock tics | `The launch is gated on approval.` / `The pane gains Overview.` / `The wrapper itself isn't the point.` |
| `missing-actor` | Actorless passives, data moving without a named sender, `says so` | `No vendor code is bundled.` / `Output goes to out/.` |
| `state-verb` | `stays`, `remains`, or `retains` in place of component behavior | `The core stays on loopback.` |
| `ownership` | Software component said to `own` a task or resource | `The plugin owns deletion.` |
| `writer` | Writer certainty, candor, field-study words, impression words, importance openers, or intent ascribed to appearance | `Observed:` / `Importantly,…` / `It is deliberately quieter than the card.` |
| `furniture` | Layout tours, bold/italic fragment lead-ins, unrequested draft metadata, unpinned dates, prose middle dots, visible count lead-ins | `This section describes…` / `**Claiming rows.** …` / `Two things:` |
| `minimizer` | Minimizing padding | `A row gets no outline at all, only a little padding.` |
| `cadence` | Clipped singular rule-book phrasing in place of natural spoken prose | `A control shows only while active, and a hidden control keeps its value.` |
| `em-dash` | Em dashes used in prose sentences for clause breaks or parenthetical asides | `The build finished—the logs stayed empty.` |
| `editorial:*` | Whole-document smells across full drafts (`>= 12` sentences): counts above visible tables/lists, split identical-shape contrasts, choppy stubs, non-actor subjects, intro/table tours, non-parallel procedures, repetitive paragraph openings | `The banner has…. The alert card has….` / `The table shows four states:` |

### Scoring and Markdown context

The parser splits Markdown into headings, paragraphs, list items, and table cells while skipping fenced code blocks, table separator rows, and code-span-only blocks or cells. When you pass `--lines`, it still parses the full file first so each scored slice keeps its heading and surrounding paragraph.

`voicecheck` sends every sentence in range to `openai/gpt-6-luna-decisions` on Vercel AI Gateway's `/v1/evaluate` endpoint, with no keyword pre-filter, in batches of up to 24 across up to 4 concurrent requests. For prose sentences, the script includes the current heading, any list introduction, the previous paragraph, whether the paragraph opens with a bold lead-in, and the enclosing paragraph. For table cells, it includes the heading, table headers, and row.

`voicecheck` reports a sentence when its problem probability reaches at least `0.60` and the model assigns one of the nine categories; it skips unclassified results. For sentences with an em dash outside backtick code spans or a bold/italic fragment lead-in at the start of a multi-sentence block, `voicecheck` adds a targeted check to the same batch so the remaining categories keep their calibration.

On full-document runs of 12 or more sentences (without `--lines` or `--no-editorial`), `voicecheck` runs a parallel whole-document editorial pass on `openai/gpt-6-luna` via `/v1/chat/completions` to catch cross-sentence and layout smells a single-sentence classifier cannot see. Pass `--editorial` to force it on short inputs or `--no-editorial` to skip it.

## Evals

The public JSONL datasets and tiered harness under [`scripts/evals/`](scripts/evals/README.md) test `voicecheck` across unit, sentence, whole-document, judge-calibration, and end-to-end writing layers without reusing examples from its prompts:

| Suite | Size | Scope | Baseline at `0.60` |
| --- | ---: | --- | --- |
| `fixtures.jsonl` (`voicecheck --selftest`) | 132 | All 9 categories (exact-category gate), bold lead-ins, code-span em dashes, hard negatives | `66/66` exact-category recall, `0/66` clean false positives |
| `corpus.jsonl` (`scripts/evals/run.py`) | 745 | 12 personal, 7 major OSS, and 8 community BB/Pi repos (READMEs, PRs, issues), max 8 rows/file | `0.76` F1 (`95% CI [0.70, 0.81]`, `PR-AUC 0.801`, `ECE 0.048`) |
| `heldout.jsonl` (`scripts/evals/run.py --heldout`) | 167 | Balanced, repo/file-disjoint split (`>= 5` positives for every automated category across OSS + community repos) | `0.88` F1 (`95% CI [0.81, 0.93]`, `PR-AUC 0.933`, `ECE 0.055`) |
| `editorial_fixtures.jsonl` (`scripts/evals/editorial_eval.py`) | 18 docs | All 7 whole-document `editorial:*` categories plus 4 clean hard-negative controls | `0.90–0.97` F1 (`1.00` prec, `0/4` clean-doc FPs) |
| `judge_anchors.jsonl` (`writing_eval.py --calibrate-judge`) | 4 drafts | Monotonic rubric validation (`slop`, `mediocre`, 0-flag `anti-gaming` trap, `crisp-human`) | `slop=1`, `anti-gaming=4`, `mediocre=5`, `crisp-human=9` |
| `writing_eval.py` (4 built-in scenarios) | 4 | `Sonnet 5.5` writes long-form docs and a PR description; `Gemini 4 Neon` (`high`) grades each draft | `8/10` (`21–23/25` dims) regression floor |

```sh
scripts/evals/suite.py --tier fast       # deterministic unit + provenance/leakage checks
scripts/evals/suite.py --tier smoke      # fast + exact-category --selftest
scripts/evals/suite.py --tier dev        # smoke + corpus.jsonl + editorial_eval.py
scripts/evals/suite.py --tier heldout    # frozen balanced heldout.jsonl at 0.60
scripts/evals/suite.py --tier all        # full pyramid including judge calibration
```
