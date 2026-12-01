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

Optional, helpful if you have many skills installed—add one line to your global `AGENTS.md` or `CLAUDE.md` so the agent fires `agent-voice` on incidental docs and commits without running `voicecheck` on chat replies:

```markdown
Before writing prose for a file or external artifact (docs, READMEs, PRs,
commits, or agent instructions), read the `agent-voice` skill and run its
`voicecheck` script on the draft. Skip `voicecheck` for in-session chat replies.
```

### Run `voicecheck`

Invoke `scripts/voicecheck` from the skill directory, or `voicecheck` if symlinked onto your `PATH`:

```sh
# Full file
voicecheck README.md

# Edited slice only (full file still parsed for Markdown context)
voicecheck --lines 120-160 docs/design.md
voicecheck --lines 10-20,120-160 docs/design.md

# Piped text, such as a commit message
git log -1 --format=%B | voicecheck -

# Scripting and custom models
voicecheck --json draft.md
voicecheck --quiet draft.md
voicecheck --model openai/gpt-6-luna-decisions draft.md
```

`--lines` accepts `START-END`, `START-`, `:END`, or a single `LINE` (`:` works in place of `-`), comma-separated or repeated, on one file or stdin. Without `--lines`, `voicecheck` concatenates multiple files and labels the output with the first file's path.

Sample output:

```text
voicecheck: 2 finding(s) in 2 sentences scored
  Judge each finding against the agent-voice standard.

  line 1  subject (0.97)
    It is deliberately quieter than the card.
    fix: name what the thing does, then what happened to it

  line 1  claim (0.72)
    A stage nobody has reached yet says Not started rather than Blocked.
    fix: state the claim; give a real contrast its own sentence

  357 ms, $0.000290, model openai/gpt-6-luna-decisions
  in <stdin>
```

`voicecheck` sorts results from highest to lowest model probability and points each line number at the start of its Markdown block (or the exact row for a table cell).

| Exit code | Meaning |
| --- | --- |
| `0` | Scored every sentence in range; none hit `0.6` with a named family. |
| `1` | One or more sentences hit `0.6` with a named family. |
| `2` | Bad flags or line range, unreadable input, missing `AI_GATEWAY_API_KEY`, or incomplete scoring. |

### The two-step pass

1. Judge each reported line against `SKILL.md`. Keep factual bounds (`no frames were measured`, `the stage has not started`, `this path runs only in tests`), and rewrite sentences that hide the actor, pad the claim, or frame the writer's confidence.
2. Scan for document-level rhythm a per-sentence scorer cannot see: consecutive sentences sharing the same length and clause shape, paragraphs narrating the layout, or paragraphs opening with a bold fragment or `It is …`. Re-run `--lines` on revised sections.

## Under the hood

### Five structural habits

The standard groups recurring structural defects into five families:

| Family | What it catches | Telltale phrasing |
| --- | --- | --- |
| `subject` | Missing actors, state verbs (`remains`, `retains`, `stays`), software ownership, vague verbs (`carries`, `gains`, `reads as`), intent on appearance | `The pane gains Overview.` |
| `writer` | Writer confidence, candor, or process ahead of the fact | `Three honest caveats…` / `Observed:` |
| `claim` | Preemptive contrasts, colon verdicts, `gate`/`gated` jargon, bold-fragment headings | `Not started rather than Blocked.` / `The result holds: five tests passed.` / `**The one question.**` |
| `reader` | Layout tours, unrequested draft metadata, middle dots, unearned uniqueness, empty count lead-ins | `This section describes…` / `Two things:` |
| `shape` | Minimizers (`just`, `simply`, `nothing but`) and uniform sentence cadence | `A row gets no outline at all, only a little padding.` |

### Full-sentence scoring with Markdown context

`voicecheck` sends every sentence in range to `openai/gpt-6-luna-decisions` on Vercel AI Gateway's `/v1/evaluate` endpoint without filtering through keyword regexes first. Keyword rules miss defects written in ordinary vocabulary and over-flag technical uses of words like `only` or `remains`.

The parser splits Markdown into headings, paragraphs, list items, and individual table cells while skipping fenced code blocks and separator rows. Every sentence reaches the model alongside bounded context—its heading, list introduction, previous paragraph, and current paragraph, or its heading, table headers, and row for a table cell—in batches of up to 24 sentences across up to 4 concurrent requests. Passing `--lines RANGE` parses the full file first to preserve that surrounding context while scoring only your edit.

`voicecheck` prints a sentence when its problem probability reaches at least `0.6` and the model assigns one of the five families, and drops unclassified results.
