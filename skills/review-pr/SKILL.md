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
4. Classify the PR's reach so passes understand who is affected today (judge
   by what ships and who runs it, because a package or repository named
   "internal" can still publish a public artifact):
   - **`production`:** live production callers, GA or public contracts, code
     shipping in a public artifact (including hidden commands or flags shipped
     in a public CLI or package), or security/data-critical code. Always run
     full depth on both approach and edge-case correctness regardless of PR
     size or worker count. This category takes precedence when a change fits
     both `production` and `pre_prod`.
   - **`pre_prod`:** unshipped pre-production code behind an off-by-default
     server feature flag (not yet exposed in a public artifact).
   - **`internal_or_test`:** internal tooling, developer scripts, or tests only.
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

Scale worker count to the PR's size and risk (preserving full depth on both
approach and edge-case correctness whenever `reach` is `production`). Individual
passes report factual tags for each finding and leave bucket assignment and
merge verdicts to the coordinator:

- **`kind`:** `bug` (logic, runtime, or security bug), `rule_violation`
  (explicit repository `MUST`/`NEVER` rule or hard CLI/wire/API contract),
  `design` (service ownership, permission boundary, mechanism fit, migration
  debt, duplication), or `question` (open trade-off or intent question).
- **`harm`:** `security_or_data` (security, privacy, consent, or data loss),
  `broken_behavior` (breaks real callers, scopes, exit codes, output contracts,
  or core behavior), `tech_debt` (wrong-service coupling, migration lock-in,
  churn trap, or avoidable duplication), or `minor` (small local polish).
- **`reach`:** `production`, `pre_prod`, or `internal_or_test` (judged by what
  ships and who runs it, not package or repository name).
- **`fix_later`:** `hard_to_undo` (persisted data, schema, public API/CLI
  contract, or security incident), `costly` (cross-service rewrite or breaking
  change), or `easy` (localized follow-up patch).
- **`proof`:** `ran_code` (reproduced by running code or tests),
  `verified_in_code` (traced directly in code, docs, or history with a concrete
  witness), `uncertain` (plausible static concern with edge uncertainty), or
  `needs_author` (depends on constraints not visible in the repo).

Give every worker pass (small PRs, substantial PRs, and re-reviews) a
contract-first brief that omits the PR author's prose summary,
self-justification, reported test claims, conclusion-seeded questions, prior
verdicts or closure prompts, and bare "no issues found" triggers. Instruct each
worker to derive the invariant and failure modes from the linked issue or
ticket and base code before judging the diff, treat PR-body non-goals as claims
to verify against the ticket rather than scope shields, and report files opened
outside the diff, invariants tested, and unverified limits even when clean.
Assign every active lens to an explicit pass; never defer a core lens to "the
parent" without running it and recording its output.

- **Small, focused PR:** run one fresh-context pass structured in two parts,
  evaluating approach, boundaries, proportionality, and readability first
  (applying `review-architecture` when installed) and correctness, claims
  versus code, and tests second, plus targeted tests and typechecks on trusted
  PRs (or inside an isolated sandbox).
- **Substantial PR:** run each applicable pass below in its own fresh-context
  worker (in parallel when the harness allows), preferring different model
  families across passes:
  - **Approach, boundaries, and architecture:** evaluate whether this is the
    right approach, service or product boundary, primitive, and code shape
    (applying `review-architecture` when installed), plus diff proportionality
    against the ticket or problem and readability and house conventions
    grounded in the closest modern peer implementation. Run this pass in its
    own fresh-context worker alongside the correctness pass, keeping it
    separate from the orchestrator so the author's framing does not anchor the
    boundary review. Give this worker the problem statement, linked specs or
    subsystem docs, recent `git log` on touched directories, and the reach
    classification. Leave line-level runtime edge cases and test nits to the
    correctness pass.
  - **Correctness, edge cases, and tests:** trace real callers, failure paths,
    contracts, and test quality, passing the reach classification. Verify that
    comments, error messages, and PR claims match live code, and that every
    writer of added or modified shared mutable state or markers has a
    production reader (not only test assertions). On trusted PRs (or inside an
    isolated sandbox), run targeted tests and typechecks for changed packages;
    for bug fixes or behavior changes with added or modified tests, run a
    revert check (temporarily revert production hunks while keeping test hunks
    to confirm the tests fail, then restore the worktree clean). Flag boundary
    mocks or fabricated fixtures that replace the layer under test and leave a
    central invariant unproven (report that invariant as unverified coverage
    rather than a minor note).
  - **Specialists (only when touched):** check migrations, security boundaries,
    UI motion, UI craft, or TUI behavior (applying `review-migrations`,
    `review-security`, `verifying-motion`, `eradicate-ui-slop`, or
    `tui-development` when installed). On security-critical, data-critical, or
    release-blocking PRs, suggest `deep-audit` (when installed) if the user has
    not asked for one.

Without worker support, run these passes sequentially in this session and
disclose that fresh-context review did not run.

## Synthesize Findings and Overall Verdict

The coordinating agent collects all pass outputs and the PR's commit history,
checks the five tags for consistency against the code, and makes the overall
review call:

- Trace every candidate finding into real callers, docs, or runtime paths
  before keeping it, and separate `introduced` issues from `inherited`
  pre-existing code (keep `inherited` issues only when the PR breaks them or
  relies on a broken invariant).
- Skip unrelated cleanup outside the PR's scope. Because blind passes omit the
  PR description, reconcile any flagged removal of a guard, permission check,
  or test against the PR's stated goal and the codebase. If a deliberate policy
  or boundary change meets its goal without introducing `security_or_data`
  harm, `rule_violation`, `broken_behavior` for callers, or `hard_to_undo`
  lock-in, drop flags on the replaced check or its obsolete tests, skip asking
  whether explicitly stated PR changes were intended, and tag an alternative
  design preference as `kind: question` or `kind: design` with `fix_later:
  easy`.
- Filter individual candidates first, then collapse clusters, then assign
  buckets using first-match precedence (keeping bucket assignment separate from
  cross-family verification status):
  1. **Drop** individual candidate findings on `pre_prod` or `internal_or_test`
     PRs (unless the user asked for an exhaustive pass) when `kind` is not
     `rule_violation` and the finding either has `harm: minor` (including
     hypothetical future-scale questions) or describes a zero-caller edge case
     with no real callers in the repo. Omit dropped findings completely; do not
     fold them into another finding's bullets or list them in a separate
     dropped section.
  2. **Collapse clusters** among the kept findings: when several kept findings
     stem from one design choice (such as unused indexes, fragile retries, lost
     history, and added deletion blast radius from a mismatched store, or
     multiple bugs clustering in one hand-rolled parser, heuristic, or forked
     module amid iterative patch-churn), merge them into one top-level
     `review_body` `design` finding and remove redundant child items (including
     test-deletion notes tied to the same behavior change). Preserve the
     strongest applicable `fix_before_merge` condition (such as a child's
     `rule_violation` or multiple-bug trigger), and keep any `rule_violation`
     finding separate unless the parent keeps `kind: rule_violation` so Rule 1
     never drops it. Keep any other child separate only when it persists even
     if the parent design stands. Run the same step-back check on re-review
     whenever fix commits introduce fresh regressions of the same class.
  3. **`question`** if `kind: question` or `proof: needs_author`.
  4. **`fix_before_merge`** if `proof` is `ran_code` or `verified_in_code` and
     any of these hold:
     - `harm: security_or_data` (regardless of `reach`),
     - `fix_later: hard_to_undo` (persisted schema/data or public contract
       lock-in),
     - `kind: rule_violation` with `harm: broken_behavior` or
       `security_or_data` (explicit repository `MUST`/`NEVER` rules or hard
       CLI/wire/API contracts, even on `pre_prod` code),
     - `harm: broken_behavior` with `reach: production` or `fix_later: costly`,
     - `kind: design` with `fix_later: costly` (wrong service ownership, wrong
       permission boundary, or forked/whack-a-mole mechanism that is expensive
       to untangle post-merge), or
     - multiple `broken_behavior` bugs in `pre_prod` code that show the change
       is not ready yet.
  5. **`follow_up`** for every remaining kept finding (including `kind: design`
     with `fix_later: easy`, `kind: rule_violation` with `harm: minor`,
     isolated `easy` `broken_behavior` bugs in `pre_prod` or
     `internal_or_test` code, and `proof: uncertain` findings).
- Choose one deterministic default overall verdict from the buckets and
  verification records, then note any eligible high-trust override separately:
  - Recommend **`Request changes`** when there is at least one
    `fix_before_merge` finding and **every** `fix_before_merge` finding has a
    `confirmed` cross-family verification record for `headRefOid`.
  - Recommend **`Comment`** when any `fix_before_merge` finding is `unverified`
    (keeping its `fix_before_merge` bucket and disclosing the missing check),
    when there are `follow_up` or `question` findings and no `fix_before_merge`
    finding, or when a central invariant is unverified due to mocked-effect
    tests or blocked checks.
  - Recommend **`Approve`** when there are no `fix_before_merge`, `follow_up`,
    or `question` findings and no central invariant is unverified due to
    mocked-effect tests or blocked checks.
  - Name which synthesis rules fired. As an explicit human reviewer override,
    note that **`Approve` with comments** or **`Comment`** can be chosen on a
    high-trust team when every `fix_before_merge` finding is verified and has
    `fix_later: easy` (or when only `follow_up` or `question` items remain); do
    not suggest approving over `hard_to_undo` or live `security_or_data`
    findings.

## Fix-Before-Merge Verification

Before recommending `Request changes`, verify every `fix_before_merge`
candidate with an independent fresh-context agent from a different model family
than the agent that raised it.

1. Give the verifier the pinned `baseRefOid`, `headRefOid`, candidate claim,
   its five tags, and code locations, and instruct it to try to disprove the
   claim or challenge its tags:
   - **Bug, security, or rule-violation candidate:** trace live callers,
     configs, guards, repo `MUST`/`NEVER` rules, and inherited baseline
     behavior, and run a minimal reproduction test or trial fix (sequentially
     in the dedicated review worktree on trusted PRs, restored clean afterward,
     or inside an isolated sandbox on untrusted PRs).
   - **Design or boundary candidate:** also give the verifier the architectural
     context and proposed cleaner boundary, and instruct it to check whether a
     real constraint (ACL, deployment topology, callers, or a prior settled
     decision) requires the PR's shape, whether the proposed alternative works
     against live callers, schemas, and sibling services, and whether
     `fix_later` is genuinely `hard_to_undo` or `costly` rather than `easy`.
2. Drop refuted claims. When verification downgrades a finding's tags (for
   example `hard_to_undo` to `easy`, `broken_behavior` to `minor`, or
   `verified_in_code` to `needs_author`) or disproves `introduced` origin,
   re-run the first-match bucket rules above and use whichever bucket they
   select (including `fix_before_merge` or Drop).
3. Keep the `Request changes` verdict only when every `fix_before_merge`
   finding passes this check (per the verdict rules above).
4. If the harness cannot run an independent agent from a different model
   family, keep the findings in `fix_before_merge` with verification status
   `unverified`, disclose the missing cross-family check, and recommend
   `Comment` without requesting changes.

## Output and Handoff

Present a concise review brief containing, in this order:

- reviewer orientation: the PR's contract, scope, and `reach` classification in
  a few lines, with a broken premise or wrong boundary flagged first;
- canonical PR link, pinned `baseRefOid` and `headRefOid`, recommended default
  verdict (`Approve`, `Comment`, or `Request changes`) with the synthesis rules
  that triggered it (including the high-trust override note when eligible under
  the verdict rules above);
- findings, one issue per finding, ordered `fix_before_merge`, then
  `follow_up`, then `question`; put cross-cutting approach or boundary
  (`review_body`) findings first within each group, followed by anchored
  findings in diff order;
- executed checks, unverified surfaces with blockers, and clean passes.

Give each finding:

- a stable slug (a short kebab-case name such as `stale-cache-key`) that
  identifies it in the brief, the handoff, and later discussion;
- the five factual tags: `kind`, `harm`, `reach`, `fix_later`, and `proof`;
- coordinator bucket: `fix_before_merge`, `follow_up`, or `question`;
- origin: `introduced` or `inherited`;
- `path:line`;
- verification details: for `ran_code`, the command and its result; for
  `verified_in_code`, the callers, rules, or paths traced;
- impact and the suggested fix or question;
- for a `fix_before_merge` finding, the finder and verifier model families and
  the verification outcome (`confirmed`, or `unverified` when no cross-family
  verifier ran).

Split an observation that covers unrelated concerns into separate findings.

On an archived repository or a closed or merged PR, keep feedback local and
stop after the brief. On an open PR in a non-archived repository, when
`pr-feedback` is installed and the harness provides an interactive PR review
card, continue directly into `pr-feedback` right after producing the brief
unless the user asked for a brief only. Pass `pr-feedback` the canonical PR
URL, base repository, pinned `baseRefOid` and `headRefOid`, reviewer
orientation, `reach` classification, every finding in brief order with all of
its fields (including its five tags and coordinator bucket), the verdict
rationale, and the cross-family verification record for each `fix_before_merge`
finding. `pr-feedback` opens the interactive review card with each finding's
code context and drafted comment (or the review summary and event when there
are zero findings); nothing posts to GitHub until the user approves, and the
user can edit, discuss, skip, or dismiss it there. Without an interactive PR
review card, stop after the brief and hand off to `pr-feedback` when the user
asks to review and post comments.

When posting directly via `gh` without `pr-feedback`, enforce the same
cross-family verification requirement before proposing `REQUEST_CHANGES`, draft
comment text with the prose-writing model, show the exact text, targets, and
review event, and wait for explicit approval.
