# agent-voice

A writing standard and linter that stop coding agents from writing padded, evasive technical prose.

[SKILL.md](SKILL.md) lists the writing rules and before/after examples. The bundled `voicecheck` CLI runs a decision model over every sentence of a Markdown file and flags the ones that break them.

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

Built for technical prose: READMEs, design docs, PR descriptions, commit messages, review write-ups, Notion or Google Docs pages, chat replies, and `AGENTS.md`.

`SKILL.md` works inside any agent with no API key or network call. `voicecheck` is optional; it sends text excerpts to Vercel AI Gateway and requires `AI_GATEWAY_API_KEY`.

## Install

```sh
npx skills add tomdale/skills -s agent-voice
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

### Enable `voicecheck` (optional)

`voicecheck` runs on Python 3.9+ using only the standard library. Export a Vercel AI Gateway key to turn it on:

```sh
export AI_GATEWAY_API_KEY="your-key"
```

Coding agents invoke `scripts/voicecheck` directly from the installed skill directory, so they need no `PATH` setup. Symlink it onto your `PATH` if you also want bare `voicecheck` in your shell (`ln -s ~/.agents/skills/agent-voice/scripts/voicecheck ~/.local/bin/voicecheck`).

## Usage

### Apply automatically on docs and PRs

Optional, helpful if you have many skills installed—add one line to your global `AGENTS.md` or `CLAUDE.md` so the agent applies `agent-voice` on incidental docs and commits without running `voicecheck` on chat replies:

```markdown
Before writing prose for a file or external artifact (docs, READMEs, PRs,
commits, or agent instructions), read the `agent-voice` skill and run its
`voicecheck` script on the draft. Skip `voicecheck` for in-session chat replies.
```

### Run `voicecheck`

Invoke `scripts/voicecheck` from the skill directory, or `voicecheck` if symlinked onto your `PATH`:

```sh
# One or more files (parsed independently with clickable path:line locations)
voicecheck README.md docs/design.md

# Edited slice only (full file still parsed for Markdown context)
voicecheck --lines 120-160 docs/design.md
voicecheck --lines 10-20,120-160 docs/design.md

# Order by file/line instead of probability, or include hints and model ID
voicecheck --sort line draft.md
voicecheck -v draft.md

# Piped text, such as a commit message
git log -1 --format=%B | voicecheck -

# Scripting and custom models
voicecheck --json draft.md
voicecheck --quiet draft.md
voicecheck --model openai/gpt-6-luna-decisions draft.md
```

`--lines` accepts `START-END`, `START-`, `:END`, or a single `LINE` (`:` works in place of `-`), comma-separated or repeated, on one file or stdin. When running inside a coding agent environment (`AI_AGENT`, `AGENT`, `PI_CODING_AGENT`, `CLAUDECODE`, `CODEX_THREAD_ID`, and similar variables), `voicecheck` omits per-item hint lines to save context tokens; pass `-v` to include hints and the model ID, or set `AI_AGENT=0` to opt out.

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

`voicecheck` sorts results from highest to lowest model probability by default (`--sort line` switches to file/line order) and points each line number at the start of its Markdown block (or the exact row for a table cell). On a TTY without `NO_COLOR`, it adds subtle ANSI styling; when piped, it prints plain text.

| Exit code | Meaning |
| --- | --- |
| `0` | Scored every sentence in range; none hit `0.65` with a named category. |
| `1` | One or more sentences hit `0.65` with a named category. |
| `2` | Bad flags or line range, unreadable input, missing `AI_GATEWAY_API_KEY`, or incomplete scoring. |

### The two-step pass

1. Judge each reported line against `SKILL.md`. Keep factual bounds (`no frames were measured`, `the stage has not started`, `this path runs only in tests`), and rewrite sentences that hide the actor, pad the claim, or frame the writer's confidence.
2. Scan for document-level rhythm a per-sentence scorer cannot see: consecutive sentences sharing the same length and clause shape, paragraphs narrating the layout, or paragraphs opening with a bold fragment or `It is …`. Re-run `--lines` on revised sections.

## Under the hood

### Eight diagnostic categories

`SKILL.md` covers the full writing standard (including contrast discipline, verdict openers, and rhetorical emphasis during drafting); `voicecheck` classifies flagged sentences into the eight highest-precision automated categories so each hint matches the sentence:

| Category | What it catches | Telltale phrasing |
| --- | --- | --- |
| `ai-tic` | Overused synthetic verbs and jargon | `The launch is gated on approval.` / `The pane gains Overview.` |
| `missing-actor` | Actorless passives, data moving without a named sender, `says so` | `No vendor code is bundled.` / `Output goes to out/.` |
| `state-verb` | `stays`, `remains`, or `retains` in place of component behavior | `The core stays on loopback.` |
| `ownership` | Software component said to `own` a task or resource | `The plugin owns deletion.` |
| `writer` | Writer certainty, candor, field-study words, impression words, importance openers, or intent ascribed to appearance | `Observed:` / `Importantly,…` / `It is deliberately quieter than the card.` |
| `furniture` | Layout tours, unrequested draft metadata, unpinned dates, prose middle dots, empty count lead-ins | `This section describes…` / `Status: draft · 2026-11-09` / `Two things:` |
| `minimizer` | Minimizing padding | `A row gets no outline at all, only a little padding.` |
| `cadence` | Clipped singular rule-book phrasing in place of natural spoken prose | `A control shows only while active, and a hidden control keeps its value.` |

### Full-sentence scoring with Markdown context

`voicecheck` sends every sentence in range to `openai/gpt-6-luna-decisions` on Vercel AI Gateway's `/v1/evaluate` endpoint without filtering through keyword regexes first. Keyword rules miss defects written in ordinary vocabulary and over-flag technical uses of words like `only` or `remains`.

The parser splits Markdown into headings, paragraphs, list items, and individual table cells while skipping CommonMark fenced code blocks and table separator rows. Every sentence reaches the model alongside bounded context—its heading, list introduction, previous paragraph, bold lead-in marker, and current paragraph, or its heading, table headers, and row for a table cell—in batches of up to 24 sentences across up to 4 concurrent requests. Passing `--lines RANGE` parses the full file first to preserve that surrounding context while scoring only your edit.

`voicecheck` prints a sentence when its problem probability reaches at least `0.65` and the model assigns one of the eight categories, and drops unclassified results.

## Evals

Three public JSONL datasets under [`scripts/evals/`](scripts/evals/README.md) measure `voicecheck` with zero verbatim overlap against its prompt:

| Suite | Size | Scope | Score at `0.65` |
| --- | ---: | --- | --- |
| `fixtures.jsonl` (`voicecheck --selftest`) | 106 | All 8 categories, hard negatives, headings, table cells | `51/51` recall, `0/55` clean false positives |
| `corpus.jsonl` (`scripts/evals/run.py`) | 738 | 12 personal, 7 major OSS, and 8 community BB/Pi repos (READMEs, PRs, issues), max 8 rows/file | `0.73` F1 (`0.69` prec, `0.78` rec, `0.91` acc) |
| `heldout.jsonl` (`scripts/evals/run.py --heldout`) | 119 | Frozen, repo/file-disjoint split (8 major OSS + 8 community BB/Pi repos: READMEs, PRs, issues) | `0.68` F1 (`0.73` prec, `0.63` rec, `0.85` acc; `0.77` F1 at `0.60`) |

```sh
scripts/voicecheck --selftest
scripts/evals/run.py
scripts/evals/run.py --heldout --threshold 0.65
```
