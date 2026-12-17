---
name: narrative
description: >
  Write a clear, scannable narrative explaining a set of code changes, why they
  exist, and how the pieces fit together. Use when asked to describe,
  summarize, or narrate branch changes, explain what changed on a branch, or
  draft a conceptual summary or handoff.
---

# Narrative

Walk a reader unfamiliar with recent development through what a set of changes
does, why it exists, and how the pieces fit together. Draft the narrative with
the prose-writing model when available.

## Preparation

Before writing:

1. Run `../../scripts/branch-context.sh` (resolved relative to this skill
   directory, with `--base <branch>` when comparing against a custom base) if
   analyzing a Git branch and branch context is not already available.
2. Read the full text of commit messages for intent and context.
3. Read the surrounding implementation prior to the change so the narrative
   fits the existing system.
4. Read the diff in full, noting the largest, riskiest, or most surprising
   files and any external or rollout dependencies.

## Audience and baseline

- Anchor the explanation against the base state (such as `main`, `master`, or a
  specified base branch): readers see the base state plus these changes, so
  describe that combined result.
- Include contrasts only against behavior that exists on the base branch, since
  readers have no visibility into earlier commits on the branch or approaches
  explored during the session. When modifying existing base-branch behavior,
  state what the base branch does today so a reader unfamiliar with the code
  understands the problem; write a progress report only when the user asks for
  one.

## Structure

- Open with a bare 1–2 sentence paragraph stating what changed, why, and any
  external dependency or rollout constraint readers need up front.
- On larger changes, group related work into 2–4 `##` sections ordered from
  user-facing or system-level behavior down to architectural details. Small
  changes need only the opening paragraph and a few bullets, with no `##`
  headings.
- Start each `##` section with a 1–2 sentence overview that stands on its own
  when skimmed. Add concise supporting bullets below it (separated by a blank
  line, `- `) when concrete details help; omit bullets when 1–2 sentences cover
  the section.
- Keep bullets short and scannable: one point per bullet, with no semicolons or
  nested parentheticals. Use a short nested bullet list when enumerating
  several related contracts or edge cases.
- When several cases share the same dimensions (for example, condition,
  behavior, and output), prefer a compact Markdown table over multi-clause
  bullets. When a change alters terminal, log, or JSON output, include a short
  sample output block when it shows the result more clearly than prose.
- Explain non-obvious design tradeoffs, call out unusually large or surprising
  files, and on multi-file diffs orient the reader with a one-sentence map of
  where the main logic lives. Omit small changes that do not help a reader
  understand the work, along with flag catalogs, error-code dumps,
  implementation-test harness trivia, single-run trace decimals, and routine
  repo chores (changesets, barrel exports) that are obvious from the file list.
- For technical case studies and architecture write-ups, reach the core
  mechanism early without spending the opening on a long product tour, avoid
  repeating numbers or facts already shown in an adjacent chart, table, or code
  comment, cover concrete limitations or rough edges, and close with the broader
  architectural implication.

## Conceptual prose

- Describe components and behaviors conceptually (`the request router`, `the
  retry policy`, `the config parser`) and keep raw file paths and unintroduced
  internal helper names out of prose unless a command, diagram, code excerpt, or
  specific callout requires them.
- When quoting code excerpts, use verbatim source (including every line the
  described behavior relies on) or label simplified pseudocode explicitly so
  invented symbols never pose as production code.
- When the target medium supports inline links (such as a GitHub PR or doc),
  hyperlink those conceptual phrases directly to the relevant files.

## Style and format

- Direct, plain, factual, and friendly without condescending. Keep perspective
  consistent from the opening section (use first person when writing for an
  author).
- Avoid fluff, meta-commentary about the document itself, inflated value
  judgments, and em dashes.
- Use emoji sparingly, only when a symbol conveys meaning more concisely than
  words.
- Output clean Markdown starting directly with the opening paragraph, with no
  `# H1` heading at the top unless the target format requires one.
