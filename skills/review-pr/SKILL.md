---
name: review-pr
description: >
  Evaluate someone else's GitHub pull request and recommend Approve, Comment,
  or Request changes. Use when reviewing a colleague's PR before deciding on a
  verdict or handing off selected findings to pr-feedback; use review-changes
  for your own local changes.
---

# Review PR

Evaluate a GitHub pull request and produce a clear verdict and candidate
findings. Keep the user's checkout and GitHub untouched during the review; hand
off approved comment candidates to `pr-feedback` when the user wants to draft
or post comments.

## Prepare

1. Fetch PR metadata (`gh pr view`) and pin the canonical PR URL, base
   repository, `baseRefOid`, `headRefOid`, and archived status (`gh repo view
   <base-repo> --json isArchived`).
2. Read existing PR reviews, review threads, and comments before reading code
   so you do not repeat answered questions or reopen settled decisions.
3. Read the PR description, linked issue or ticket, repository instructions
   (`AGENTS.md`, `CLAUDE.md`), and the complete diff. Summarize the PR's
   contract and scope in a few lines; if the premise itself is broken, flag
   that at the top before evaluating details.
4. Separate checkout isolation from execution isolation: static inspection of
   surrounding callers needs only a disposable detached worktree (one per
   worker if commands run, deleted afterward). Run untrusted PR tests or setup
   scripts only inside an isolated sandbox without host credentials, shared
   services, or unrestricted network; otherwise review statically and disclose
   the blocked execution.

## Review Passes

Scale review depth to the PR's size and risk:

- **Small, focused PR:** run one fresh-context pass.
- **Substantial PR:** run each applicable pass below in its own fresh-context
  worker (in parallel when the harness allows), preferring different model
  families across passes:
  - **Correctness, edge cases, and tests:** trace real callers, failure paths,
    contracts, and test quality. Omit the PR author's prose summary from this
    brief so the reviewer verifies behavior directly from code and linked
    requirements.
  - **Design and scope:** check abstraction fit, duplicate mechanisms,
    structural invariants, and scope proportionality (applying
    `review-architecture` when installed).
  - **Specialists (only when touched):** check migrations, security boundaries,
    UI motion, UI craft, or TUI behavior (applying `review-migrations`,
    `review-security`, `verifying-motion`, `eradicate-ui-slop`, or
    `tui-development` when installed). On security-critical, data-critical, or
    release-blocking PRs, suggest `deep-audit` (when installed) if the user has
    not asked for one.

Without worker support, run these passes sequentially in this session and
disclose that fresh-context review did not run.

## Calibration

- Trace every candidate bug into real callers or runtime paths before raising
  it.
- Separate bugs `introduced` by the PR from `inherited` pre-existing code; flag
  inherited code only when the PR breaks it or relies on a broken invariant.
- Avoid demanding refactors outside the PR's scope unless a simpler shape
  removes a real bug or maintenance trap.

## Output and Handoff

Present a concise review brief containing:

- canonical PR link, pinned `baseRefOid` and `headRefOid`, and recommended
  disposition (`Approve`, `Comment`, or `Request changes`);
- blocking issues first, followed by non-blocking suggestions and clarifying
  questions, each with `path:line`, `introduced` or `inherited`, verification
  mode (`executed` command or `static`), impact, and suggested fix or question;
- executed checks, unverified surfaces with blockers, and clean passes.

On an archived repository, keep feedback local. Otherwise ask which findings
the user wants to post and hand off the canonical PR URL, base repository,
reviewed `headRefOid`, and selected candidate locations to `pr-feedback` when
installed (or draft comment text with the prose-writing model, show the exact
text, targets, and review event, and wait for explicit approval before posting
via `gh`).
