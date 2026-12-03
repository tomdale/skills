---
name: pr-feedback
description: >
  Draft, get user approval for, and post GitHub pull request comments through a
  pending review. Use only when turning review findings or notes into GitHub
  comments or submitting a PR review; use review-pr to evaluate a PR first.
---

# PR Feedback

Turn evaluated PR findings or local review notes into high-signal GitHub review
comments. Prefer precise inline comments for code-specific concerns, reserve
the general review body for cross-cutting themes, draft human-facing comment
text with the prose-writing model, and post nothing until the user explicitly
approves the exact text, targets, and review event.

## Prepare

1. When handed off from `review-pr`, use the canonical PR URL, base repository,
   reviewed `headRefOid`, candidate locations, and cross-family verification
   records for any blocking issues; otherwise look up the PR with `gh pr view`.
   Always verify the PR's current `headRefOid`, open state, and
   `gh repo view <base-repo> --json isArchived` before writing. Keep feedback
   local on archived repositories.
2. Read the diff, surrounding code, relevant tests, existing PR threads, and
   any local review notes. If the PR has not been evaluated yet, run
   `review-pr` when installed (otherwise inspect the diff, callers, and tests
   directly before drafting); use `walkthrough` only to understand changes or
   develop local review notes.
3. Group candidate feedback into inline comments first and general review
   themes second.
4. When `agent-voice` is installed, configured, and permitted for the content,
   run `voicecheck -` on drafted comment bodies and judge each finding against
   its standard; otherwise review prose manually and note `voicecheck` did not
   run.

Do not post discovery notes, rough drafts, or unapproved comments to GitHub.

## Comment Structure

Apply these formatting rules to drafted review comments:

- Never include a header, title, label, or introductory heading (such as
  `## Review` or `**Summary:**`); begin directly with the review text.
- Open every general (top-level) PR review comment with one friendly BLUF
  sentence that states the overall disposition and prepares the reader for the
  feedback below. Inline comments open directly with the issue or question they
  address.
- For each issue described in a comment, explain how it manifests in three
  parts:
  1. A short, plain-English description of the issue in 1-2 sentences.
  2. A numbered step-by-step walkthrough of a concrete example scenario that
     causes the issue to manifest, with concise references to the specific code
     involved in each step.
  3. Any remaining essential notes, qualifiers, suggestions, or questions in a
     paragraph or list below the walkthrough.
  Skip the walkthrough for purely clarifying questions or single-line comments
  where no failure scenario applies.
- Format file paths and symbol references as clickable Markdown links to the
  exact commit blob and line range, such as
  ``[`fn`](https://github.com/<org>/<repo>/blob/<sha>/<path>#L10-L20)``, to
  reduce path noise and let the reader navigate straight to the code.
  Percent-encode parentheses and brackets in route paths (`(dir)` as `%28dir%29`,
  `[param]` as `%5Bparam%5D`) so Markdown links parse cleanly, and verify every
  path and line number against the target commit.
- Omit ephemeral CI check outcomes (such as cancelled or superseded runs) from
  permanent GitHub review comments; discuss CI only when a failure exposes a
  defect in the change.

## Draft Inline Comments

Show every proposed inline comment in full before posting anything to GitHub:

- The file, diff anchor, and nearby code or line range.
- The exact Markdown body to post, following `Comment Structure`.
- A prompt asking the user to approve, edit, or skip.

Batch related inline comments into one approval pass when presenting a compact
set of findings, or walk through them one at a time (waiting for the user's
response before proposing the next comment) when the user prefers iterating
individually. Wait for explicit approval before posting, and ask for renewed
approval whenever wording, anchors, or targets change.

Good comments:

- Cite specific code and behavior.
- Frame concerns, where appropriate, as a suggestion or clarifying question. For
  example, prefer "Could we derive this from the raw trigger text so unfurl
  metadata cannot authorize a URL?" over "Please derive this from the raw
  trigger text."
- Ask the contract, ownership, lifecycle, state, failure-mode, or test-coverage
  question that the code raises.
- Explain why the question matters without overstating certainty.
- Tag requested reviewers exactly as the user asks.

Avoid:

- Vague architectural discomfort without code evidence.
- Long lists of unrelated concerns in one inline comment.
- Nitpicks unless they point at a real modeling or maintainability issue.
- Rephrasing local environment workarounds as verification instructions.

## Use Pending Reviews

Use a pending GitHub PR review for approved inline comments rather than
creating standalone PR comments unless the user explicitly asks.

1. Before writing, inspect the authenticated reviewer's existing pending
   reviews on the PR so you never silently adopt or submit unrelated draft
   comments.
2. Compute GitHub diff positions from the aggregate PR diff (`gh pr diff
   --patch` at the verified `headRefOid`); if the PR head changed since review,
   revalidate affected anchors and show the updated placement before posting.
3. Create the pending review with the first approved inline comment via the
   GitHub REST review creation endpoint, record its id and node id, and append
   later approved comments to that pending review via GitHub GraphQL
   `addPullRequestReviewComment` (`pullRequestReviewId`, `commitOID`, `path`,
   `position`, `body`) when REST cannot append.

If a GitHub API call fails, explain the failure briefly, preserve the approved
comment text locally, and choose the least surprising recovery path. Do not
submit the pending review while recovering from comment-posting failures.

## Final Review Submission

Before proposing or submitting a `REQUEST_CHANGES` review, verify every
blocking issue with an independent fresh-context agent from a different model
family than the agent that raised it. Instruct the verifier to try to disprove
each claim against live callers, inherited baseline behavior, and runtime paths
(or with an isolated sandbox reproduction when feasible). Run this verification
pass before proposing `REQUEST_CHANGES` whenever a blocking issue comes from
local review notes, a single-family review, or a stale head SHA. Drop refuted
issues, reclassify non-blocking ones, and switch the proposed event to
`COMMENT` or `APPROVE` when no verified blocking issues exist. If the harness
cannot run an agent from a different model family, do not submit
`REQUEST_CHANGES`; disclose the missing verification and propose `COMMENT` or
leave the review pending until cross-family verification runs.

After finishing inline comments (or for a general review with zero inline
comments):

1. Draft the general review body (if any) connecting cross-cutting themes
   without repeating inline walkthroughs, following `Comment Structure`.
2. Show the user the destination PR, GitHub review event (`COMMENT`, `APPROVE`,
   or `REQUEST_CHANGES`), the complete list of pending inline comments to be
   submitted, the exact general review body, and (for `REQUEST_CHANGES`) the
   finder and verifier model families and verification summary for each
   blocking issue.
3. Submit the review only after the user explicitly approves that exact
   destination, event, comment set, and body.

## Completion

Report the submitted review URL (or pending review id), the GitHub review
event, the count of inline comments included, and whether a general review
comment was submitted.
