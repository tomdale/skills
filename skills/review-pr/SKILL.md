---
name: review-pr
description: >
  Evaluate someone else's GitHub pull request and recommend Approve, Comment,
  or Request changes. Use when reviewing a colleague's PR before deciding on a
  verdict or handing off findings to pr-feedback; use review-changes for your
  own local changes.
---

# Review PR

Evaluate a GitHub pull request and produce a clear verdict and a set of
findings, one issue each. Keep the user's checkout and GitHub untouched during
the review.

## Prepare

1. Fetch PR metadata (`gh pr view`) and pin the canonical PR URL, base
   repository, `baseRefOid`, `headRefOid`, fork status (`isCrossRepository`),
   and archived status (`gh repo view <base-repo> --json isArchived`).
2. Read existing PR reviews, review threads, and comments before reading code
   so you do not repeat answered questions or reopen settled decisions.
3. Read the PR description, linked issue or ticket, repository instructions
   (`AGENTS.md`, `CLAUDE.md`), and the complete diff. Summarize the PR's
   contract and scope in a few lines; if the premise itself is broken, flag
   that at the top before evaluating details.
4. Classify PR trust and set up execution before going deep:
   - **Trusted PRs** (same-repository branches where `isCrossRepository` is
     `false` in repositories the user works on, or PRs the user explicitly
     trusts for local execution): execute targeted tests, typechecks, and
     validation edits (reproduction tests, revert checks, or trial fixes) in a
     dedicated review worktree. Overlap read-only passes with any background
     dependency setup in that worktree. Run mutating checks (revert checks,
     file-editing reproductions, or trial fixes) after parallel read-only
     passes finish, sequentially (one mutating worker at a time, never
     concurrently with readers or other writers on the same tree), and revert
     any temporary review edits and delete scratch files and temp directories
     created during validation afterward. When invoked from a non-dedicated
     user checkout, leave it untouched and create a disposable detached
     worktree (deleted afterward).
   - **Untrusted PRs** (all other PRs, including cross-repository forks where
     `isCrossRepository` is `true` and code from unknown external contributors
     without explicit local-execution trust from the user): execute any PR code
     or dependency code (tests, setup scripts, inline runtime imports, or
     unpacked packages) only inside an isolated sandbox without host
     credentials, shared services, or unrestricted network; otherwise review
     statically and disclose the blocked execution.

## Review Passes

Scale review depth to the PR's size and risk:

- **Small, focused PR:** run one fresh-context pass, plus targeted tests and
  typechecks on trusted PRs (or inside an isolated sandbox).
- **Substantial PR:** run each applicable pass below in its own fresh-context
  worker (in parallel when the harness allows), preferring different model
  families across passes:
  - **Correctness, edge cases, and tests:** trace real callers, failure paths,
    contracts, and test quality. Omit the PR author's prose summary from this
    brief so the reviewer verifies behavior directly from code and linked
    requirements. On trusted PRs (or inside an isolated sandbox), run targeted
    tests and typechecks for changed packages; for bug fixes or behavior
    changes with added or modified tests, run a revert check (temporarily
    revert production hunks while keeping test hunks to confirm the tests fail,
    then restore the worktree clean).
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

## Blocking Issue Verification

Before recommending `Request changes`, verify every candidate blocking issue
with an independent fresh-context agent from a different model family than the
agent that raised it.

1. Give the verifier the pinned `baseRefOid`, `headRefOid`, candidate claim,
   and code locations, and instruct it to try to disprove the claim by tracing
   live callers, configs, guards, and inherited baseline behavior, and by
   running a minimal reproduction test or trial fix (sequentially in the
   dedicated review worktree on trusted PRs, restored clean afterward, or
   inside an isolated sandbox on untrusted PRs).
2. Drop refuted claims, and reclassify claims whose severity or PR-introduced
   status fails verification as `non_blocking` findings.
3. Recommend `Request changes` only when at least one candidate blocking issue
   passes cross-family verification as blocking.
4. If the harness cannot run an independent agent from a different model
   family, label the candidate blocking issues `unverified`, disclose the
   missing cross-family check, and recommend `Comment` without requesting
   changes.

## Output and Handoff

Present a concise review brief containing, in this order:

- reviewer orientation: the PR's contract and scope in a few lines, with a
  broken premise flagged first;
- canonical PR link, pinned `baseRefOid` and `headRefOid`, and recommended
  disposition (`Approve`, `Comment`, or `Request changes`);
- findings, one issue per finding, ordered blocking, then non-blocking, then
  questions, in diff order within each group;
- executed checks, unverified surfaces with blockers, and clean passes.

Give each finding:

- a stable slug (a short kebab-case name such as `stale-cache-key`) that
  identifies it in the brief, the handoff, and later discussion;
- disposition: `blocking`, `non_blocking`, or `question`;
- origin: `introduced` or `inherited`;
- `path:line`;
- verification method and result: `executed` with the command and its result,
  or `static` with the callers and paths traced;
- impact and the suggested fix or question;
- for a blocking finding, the finder and verifier model families and the
  verification outcome (`confirmed`, or `unverified` when no cross-family
  verifier ran).

Split an observation that covers unrelated concerns into separate findings.

On an archived repository or a closed or merged PR, keep feedback local and
stop after the brief. On an open PR in a non-archived repository, when
`pr-feedback` is installed and the harness provides an interactive PR review
card, continue directly into `pr-feedback` right after producing the brief
unless the user asked for a brief only. Pass `pr-feedback` the canonical PR
URL, base repository, pinned `baseRefOid` and `headRefOid`, reviewer
orientation, every finding in brief order with all of its fields, and the
cross-family verification record for each blocking finding. `pr-feedback` opens
the interactive review card with each finding's code context and drafted
comment (or the review summary and event when there are zero findings); nothing
posts to GitHub until the user approves, and the user can edit, discuss, skip,
or dismiss it there. Without an interactive PR review card, stop after the
brief and hand off to `pr-feedback` when the user asks to review and post
comments.

When posting directly via `gh` without `pr-feedback`, enforce the same
cross-family verification requirement before proposing `REQUEST_CHANGES`, draft
comment text with the prose-writing model, show the exact text, targets, and
review event, and wait for explicit approval.
