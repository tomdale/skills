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
   so you do not repeat answered questions or reopen settled decisions. Treat
   an unresolved premise or scope question from a reviewer or system owner as a
   cue to evaluate that premise rigorously, because leaving it untested misses
   core architectural risks.
3. Read the PR description, linked issue or ticket, repository instructions
   (`AGENTS.md`, `CLAUDE.md`), subsystem `README` or architecture docs, linked
   design specs, `git log -n 15 --oneline` on the touched directories, and the
   complete diff. Separate the underlying problem from the PR's chosen
   approach, and summarize the contract and scope in a few lines; if the
   premise or service boundary is broken, flag that at the top before
   evaluating details.
4. Classify the PR's maturity and blast radius so passes calibrate severity:
   - **Pre-production, internal, test-only, or behind an off-by-default feature
     flag:** focus on premise and boundary issues, real correctness bugs,
     security, data loss, and explicit repository `MUST`/`NEVER` standards;
     skip speculative edge-case nits. Judge maturity by what ships and who runs
     it, because a package named "internal" can still publish a public
     artifact.
   - **Production, GA, public contract, or security/data-critical:** run full
     depth on both approach and edge-case correctness. When a change fits both
     categories (such as a security-critical change behind a feature flag),
     this category takes precedence.
5. Classify PR trust and set up execution before going deep:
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

- **Small, focused PR:** run one fresh-context pass structured in two parts,
  evaluating approach and boundaries first (applying `review-architecture` when
  installed) and correctness and tests second, plus targeted tests and
  typechecks on trusted PRs (or inside an isolated sandbox).
- **Substantial PR:** run each applicable pass below in its own fresh-context
  worker (in parallel when the harness allows), preferring different model
  families across passes:
  - **Approach, boundaries, and architecture:** evaluate whether this is the
    right approach, service or product boundary, primitive, and code shape
    (applying `review-architecture` when installed). Run this pass in its own
    fresh-context worker alongside the correctness pass, keeping it separate
    from the orchestrator so the author's framing does not anchor the boundary
    review. Give this worker the problem statement, linked specs or subsystem
    docs, recent `git log` on touched directories, and the maturity
    classification. Scope this pass strictly to approach, boundaries, and
    design, leaving line-level runtime edge cases and test nits to the
    correctness pass.
  - **Correctness, edge cases, and tests:** trace real callers, failure paths,
    contracts, and test quality. Omit the PR author's prose summary from this
    brief so the reviewer verifies behavior directly from code and linked
    requirements, while passing the maturity classification to calibrate
    severity. On trusted PRs (or inside an isolated sandbox), run targeted
    tests and typechecks for changed packages; for bug fixes or behavior
    changes with added or modified tests, run a revert check (temporarily
    revert production hunks while keeping test hunks to confirm the tests fail,
    then restore the worktree clean).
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
- Apply the maturity classification before raising findings: on pre-production,
  flagged, or internal changes, drop speculative edge cases and minor polish
  nits unless they break real callers, lose data, introduce a security defect,
  or violate an explicit repository `MUST`/`NEVER` standard. Reserve `blocking`
  for defects that break live production callers, lose data, open a security or
  privacy hole, violate an explicit `MUST`/`NEVER` standard, or lock in wrong
  service ownership or irreversible migration debt; on pre-production or
  off-by-default flagged code, downgrade edge cases that meet none of those
  blocking criteria to `non_blocking`.
- Skip unrelated cleanup outside the PR's scope, while challenging the PR's
  core approach or boundary whenever a cleaner boundary avoids leaking
  internals, misplacing service ownership, or locking in migration debt.
  Default uncertain design trade-offs where external constraints could justify
  the author's choice to `question` or `non_blocking`. Similarly, when a PR's
  explicit goal is a deliberate policy or trade-off change that meets its
  stated goal and trips none of the blocking criteria above, raise an
  alternative design preference (such as splitting a permission into a new
  resource) as a `question` or `non_blocking` rather than `blocking`.
- Inspect all pass outputs and the PR's commit history together before writing
  the brief. When several issues stem from one design choice, synthesize that
  shared cause at the top as a `review_body` finding ahead of individual
  edge-case fixes. Examples include unused indexes, fragile retry logic, lost
  history, and added deletion blast radius from a mismatched store, or multiple
  bugs clustering in the same hand-rolled parser, heuristic, or forked module
  amid iterative patch-churn where fixing one edge case breaks another. Run the
  same step-back check on re-review whenever fix commits introduce fresh
  regressions of the same class.

## Blocking Issue Verification

Before recommending `Request changes`, verify every candidate blocking issue
with an independent fresh-context agent from a different model family than the
agent that raised it.

1. Give the verifier the pinned `baseRefOid`, `headRefOid`, candidate claim,
   and code locations, and instruct it to try to disprove the claim:
   - **Correctness or security candidate:** trace live callers, configs,
     guards, and inherited baseline behavior, and run a minimal reproduction
     test or trial fix (sequentially in the dedicated review worktree on
     trusted PRs, restored clean afterward, or inside an isolated sandbox on
     untrusted PRs).
   - **Approach or boundary candidate:** also give the verifier the
     architectural context and proposed cleaner boundary, and instruct it to
     check whether a real constraint (ACL, deployment topology, callers, or a
     prior settled decision) requires the PR's shape, whether the proposed
     alternative works against live callers, schemas, and sibling services, and
     what concrete harm merging as-is causes (broken scopes or callers, leaked
     internals, wrong service coupling, or migration lock-in).
2. Drop refuted claims, and reclassify claims whose severity, `introduced`
   origin, or concrete architectural harm fails verification as `non_blocking`
   or `question`.
3. Recommend `Request changes` only when at least one candidate blocking issue
   passes cross-family verification as blocking.
4. If the harness cannot run an independent agent from a different model
   family, label the candidate blocking issues `unverified`, disclose the
   missing cross-family check, and recommend `Comment` without requesting
   changes.

## Output and Handoff

Present a concise review brief containing, in this order:

- reviewer orientation: the PR's contract, scope, and maturity classification
  in a few lines, with a broken premise or wrong boundary flagged first;
- canonical PR link, pinned `baseRefOid` and `headRefOid`, and recommended
  disposition (`Approve`, `Comment`, or `Request changes`);
- findings, one issue per finding, ordered blocking, then non-blocking, then
  questions; put cross-cutting approach or boundary (`review_body`) findings
  first within each group, followed by anchored findings in diff order;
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
orientation, maturity classification, every finding in brief order with all of
its fields, and the cross-family verification record for each blocking finding. `pr-feedback` opens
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
