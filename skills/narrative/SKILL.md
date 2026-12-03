---
name: narrative
description: Generate a clear, scannable narrative of the changes on the current branch for a GitHub PR description or comment. Use when the user asks to describe, summarize, or narrate branch changes, write a PR description, or explain what changed on a branch.
---

# Narrative

Walk a reader with no familiarity with recent development through what this
branch changes, why it changes it, and where to look in the diff. Draft the
PR description or comment with the prose-writing model when available.

## Preparation

Before writing:

1. Run `../../scripts/branch-context.sh` (resolved relative to this skill
   directory, with `--base <branch>` for a stacked PR) when branch context is
   not already available. It prints commits, changed files, `github_repo`,
   `head_sha`, open PR metadata, verified Vercel preview deployment URLs when
   available, and precomputed `#diff-<sha256>` anchors.
2. Read the full text of commit messages on the branch for intent and context.
3. Read the surrounding implementation prior to the change so the narrative
   fits the existing system.
4. Read the diff in full, noting the largest, riskiest, or most surprising
   files and any external or rollout dependencies.

## Audience and baseline

- Anchor the description against the PR base branch (`main`, `master`, or the
  base layer in a stack): reviewers see the base branch plus this PR, so
  describe that combined state.
- Include contrasts only when the prior state exists on the base branch; write
  a progress report only when the user asks for one.

## Structure

- Open with a bare 1–2 sentence paragraph stating what changed, why, and any
  external dependency or rollout constraint reviewers need up front.
- On larger changes, group related work into 2–4 `##` sections ordered from
  user-facing or system-level behavior down to architectural details. Small PRs
  need only the opening paragraph and a few bullets, with no `##` headings.
- Start each `##` section with a 1–2 sentence overview that stands on its own
  when skimmed. Add concise supporting bullets below it (separated by a blank
  line, `- `) when concrete details help; omit bullets when 1–2 sentences cover
  the section.
- Keep bullets short and scannable: one point per bullet, with no semicolons or
  nested parentheticals. Use a short nested bullet list when enumerating
  several related contracts or edge cases.
- Explain non-obvious design tradeoffs, call out unusually large or surprising
  files, and on multi-file diffs orient the reader with a one-sentence map of
  where the main logic lives. Omit small changes that do not help a reviewer
  understand the PR, along with flag catalogs, error-code dumps, and routine
  repo chores (changesets, barrel exports) that are obvious from the file list.

## Conceptual prose and diff links

- Describe components and behaviors conceptually (`the request router`, `the
  retry policy`, `the config parser`) and hyperlink those phrases directly to
  the relevant file in the diff. Keep raw file paths and internal symbol names
  out of prose unless a command or specific callout requires them.
- Copy the precomputed `#diff-<sha256>` anchors from `branch-context.sh` (or
  compute SHA-256 of the exact repo-relative UTF-8 path with no leading slash
  and no trailing newline; hash the destination path for renames and the
  original path for deletes). Never guess or invent a hash.
- Choose the URL target based on PR state:
  - Existing PR: `https://github.com/<owner>/<repo>/pull/<number>/files#diff-<sha256>`
  - Unopened PR (no PR number yet): `https://github.com/<owner>/<repo>/compare/<base>...<head>#diff-<sha256>` for diff hunks, or `https://github.com/<owner>/<repo>/blob/<head-sha>/<path>` for durable file links
  - Directories (which have no `#diff-` anchor): `https://github.com/<owner>/<repo>/tree/<head-branch>/<dir>`

## Preview deployment links

- When `branch-context.sh` prints a `== vercel preview deployments ==` section
  and the diff changes user-visible routes, pages, docs, or UI, include deep
  links to specific examples of those changes on the preview deployment (link
  to the affected pages, routes, sections, or anchors, using the root URL only
  when the change lives on the landing page).
- In multi-project repositories, match each changed surface to its Vercel
  project using the `root_directory` column printed by `branch-context.sh`.
- Prefer the stable git-branch preview URL when available so PR description
  links reflect follow-up commits; never guess or construct a preview hostname.
- Skip preview links when `branch-context.sh` finds no verified preview URL or
  when the diff touches only backend, tooling, or test files with no
  user-visible surface.

## Verification and gaps

- Omit a testing or verification section when automated CI checks already tell
  the whole story. Do not repeat passing unit test counts, linter runs, or
  type-checks that CI displays.
- Include a `## Verification and gaps` (or `## Verification`) section only when
  there is information CI cannot show:
  - Mock boundaries or unverified surfaces (unshipped backend endpoints,
    missing E2E or staging coverage, platform limits)
  - Non-obvious edge cases or invariants covered inside a large test diff
  - Manual or real-world checks you ran outside CI and what they showed
  - A copy-pasteable command to exercise the change locally when helpful

## Style

- Direct, plain, factual, and friendly without condescending.
- Avoid fluff, meta-commentary about the document itself, inflated value
  judgments, and emdashes.
- Use emoji sparingly, only when a symbol conveys meaning more concisely than
  words.

## Format

- Output Markdown ready for a GitHub PR body or comment.
- Provide a concise PR title separately when writing a PR description, and keep
  the body starting directly with the opening paragraph (no `# H1` title inside
  the body).
