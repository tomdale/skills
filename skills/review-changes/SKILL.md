---
name: review-changes
description: >
  Audit local or agent-generated changes (uncommitted edits or the current
  branch) before committing or opening a PR, using fresh-context review passes
  and revert-checked tests. Use for pre-ship review of your own changes; use
  review-pr for someone else's PR and deep-audit for exhaustive multi-model
  sign-off.
---

# Review Changes

Audit a completed batch of local or agent-generated changes against their base
commit before shipping. Keep the working tree, shared branches, and external systems untouched during the audit. Apply fixes only
after the audit finishes and the user approves edits, and show the user the
exact content and get explicit approval before publishing anything externally.

## Prepare

1. Pin the base commit SHA (defaulting to the merge base with the repository's
   default branch) and capture one immutable snapshot of the intended tracked
   and untracked changes so mid-review edits cannot hide behind unchanged SHAs.
2. Read repository instructions (`AGENTS.md`, `CLAUDE.md`, nested package
   guides, and local skills under touched packages such as
   `<package>/.agents/skills/`), subsystem `README` or architecture docs,
   linked specs, `git log -n 15 --oneline` on touched directories, the full
   diff, nearby callers, and lockfile-pinned dependency source where changes
   cross package boundaries. Separate the underlying problem from any ticket's
   suggested remediation so passes evaluate whether the chosen mechanism fits
   the codebase.
3. Give each worker that runs commands its own disposable worktree initialized
   from the snapshot, and delete it afterward. Keep static passes read-only.

## Passes

Run all three core passes for every substantive implementation change (for
documentation-only changes, run Approach and architecture plus prose checking),
and add specialist passes only when the diff hits their surface. Run each
active pass in its own fresh-context worker (in parallel when the harness
allows), preferring different model families across passes and synthesizing in
the strongest available model. Assign every active lens to an explicit worker
pass; never defer a core lens to "the parent" without executing it and
recording its output.

Give every worker a contract-first brief that omits author summaries,
self-justification, reported test results, conclusion-seeded questions, prior
verdicts or closure prompts (including on delta re-reviews), and bare "no
issues found" triggers. Pass the pinned base SHA, snapshot or worktree path,
changed paths, user acceptance criteria, and repository guidance to Correctness
and Tests; additionally pass the underlying problem statement, subsystem docs,
and recent `git log` on touched directories to Approach and architecture,
authorizing it to challenge a ticket's or prompt's suggested remediation.
Instruct every worker to derive the invariant and failure modes from the
problem statement and base code before judging the diff, treat stated non-goals
as claims to verify against the problem rather than exclusions, and report
files opened outside the diff, invariants tested, and unverified limits even
when clean.

Each worker pass tags every finding with these factual fields and leaves bucket
assignment and shipping verdicts to the coordinator:

- **`kind`:** `bug`, `rule_violation` (explicit repository `MUST`/`NEVER` rule
  or hard CLI/wire/API contract), `design` (service ownership, permission
  boundary, mechanism fit, migration debt, duplication), or `question`.
- **`harm`:** `security_or_data`, `broken_behavior`, `tech_debt`, or `minor`.
- **`reach`:** `production` (includes code shipping in a public artifact even
  behind a hidden command or flag), `pre_prod` (unshipped pre-production code
  behind an off-by-default server flag), or `internal_or_test` (judge by what
  ships and who runs it, not by package or repository name).
- **`fix_later`:** `hard_to_undo` (persisted data, schema, public contract, or
  security incident), `costly` (cross-service rewrite or breaking change), or
  `easy` (localized follow-up patch).
- **`proof`:** `ran_code`, `verified_in_code`, `uncertain`, or `needs_author`.

- **Correctness and contracts:** trace changed code into real callers and
  contracts. Compatibility is owed only to deployed shapes, durable data, or
  resumable in-flight work; shims for unshipped intermediate shapes are cruft.
  Verify that comments, error messages, and descriptions match live code, and
  that every writer of added or modified shared mutable state or markers has a
  production reader (not only test assertions). Check destructive-operation
  guardrails (confirmations before mutation, dry-run/non-interactive behavior,
  recovery paths, fail-closed defaults) and confirm secrets stay out of logs,
  errors, tests, and fixtures.
- **Tests and validation** (dedicated disposable worktree): check that tests
  assert user-visible or contract-level outcomes, including negative and
  failure paths. When a change adds CLI or user-facing modes, confirm tests
  cover non-interactive mode without machine-format flags (such as without
  `--json`) and assert rendered human output for any partial, unchanged, or
  canceled states the command supports. Whenever the diff adds or modifies tests for a fix or behavior
  change, run those tests on the reviewed snapshot first to confirm they pass,
  identify the assertion that should distinguish the fix, then revert only
  production hunks to base while keeping test hunks intact (even in shared
  files), rerun, and record which assertions fail by name. Treat compile,
  import, or setup failures as inconclusive for behavioral coverage; flag tests
  that still pass after reverting production as weak coverage, or state why a
  revert check did not run (including a behavior fix with no added or updated
  tests). Flag boundary mocks or fabricated fixtures that replace the layer
  under test and leave a central invariant unproven (report that invariant as
  unverified coverage rather than a minor note), conditional CI skips, and
  tests pinning private details or exact prompt phrasing.
- **Approach and architecture:** evaluate premise, boundaries, and design fit
  (applying `review-architecture` when installed), readability and house
  conventions grounded in the closest modern peer implementation in the same
  package, reuse of shared utilities and SDKs before adding local helpers,
  durable documentation, diff proportionality, unintended lockfile or generated
  churn, and missing repository-required artifacts. Audit every added adapter,
  tool- or feature-specific branch inside shared infrastructure, permission
  bridge, core-type widening, or fallback path for workaround smell, treat
  backports and cited failure modes as hypotheses to verify in code, check
  `git log` for unacknowledged reversals of recent contracts, and verify native
  cleanliness of prompts, scripts, and configs. Scope this pass to approach,
  boundaries, and design, leaving line-level runtime bugs to Correctness and
  contracts.
- **Specialists (only when touched):** `review-migrations`, `review-security`,
  `verifying-motion`, `eradicate-ui-slop`, `tui-development`, and `voicecheck`
  (from `agent-voice` when installed and configured) on docs, comments, help
  text, changelogs, examples, or model-facing prose. Draft any human-facing
  prose edits with the prose-writing model. On security-critical,
  data-critical, or release-blocking changes, suggest `deep-audit` (when
  installed) if the user has not asked for one.

Without worker support, run these passes sequentially in this session and
disclose that fresh-context review did not run.

## Synthesize and Dispose

Synthesize worker reports in the strongest reasoning model; if this session
runs on a weaker model than the workers, escalate or ask the user before
making a shipping recommendation.

1. Confirm every worker returned a complete report before counting its pass
   complete or clean.
2. Compare current `HEAD` and working content against the original snapshot; if
   anything changed mid-review, re-run affected passes on the delta or scope
   the verdict explicitly to the original snapshot. Close a candidate issue as
   resolved by a later commit only after tracing or running the underlying
   mechanism, never from a diff skim alone.
3. Deduplicate identical issues while keeping each distinct failure mode as its
   own item, note independent multi-worker agreement, require every reported
   issue to trace to the diff and a real caller or contract, and drop
   speculative or no-precedent complaints.
4. Check every finding's tags against the code, filter individual candidates
   first, collapse shared-root-cause clusters, and assign coordinator buckets
   using first-match precedence (mapped strictly onto user-stated shipping
   conditions and repository requirements):
   1. **Drop** individual candidate findings on `pre_prod` or
      `internal_or_test` changes (unless the user asked for an exhaustive pass)
      when `kind` is not `rule_violation` and the finding either has
      `harm: minor` or describes a zero-caller edge case with no real callers
      in the repo. Omit dropped findings completely; do not fold them into
      another finding's bullets or list them in a separate dropped section.
   2. **Collapse clusters** among the kept findings: when two or more kept
      issues across passes (or iterative fix commits that break adjacent edge
      cases in the same hand-rolled parser, heuristic, or forked module) share
      one root cause in the chosen approach, merge them into one top-level
      `design` finding. Preserve the strongest applicable `fix_before_ship`
      condition (such as a child's `rule_violation` or multiple-bug trigger),
      and keep any `rule_violation` finding separate unless the parent keeps
      `kind: rule_violation` so Rule 1 never drops it. Keep any other child
      separate only when it persists even if the parent approach stands.
   3. **`follow_up`** if `kind: question` or `proof: needs_author`.
   4. **`fix_before_ship`** if `proof` is `ran_code` or `verified_in_code` and
      any of these hold:
      - `harm: security_or_data` (regardless of `reach`),
      - `fix_later: hard_to_undo` (migration debt, schema or public contract
        lock-in),
      - `kind: rule_violation` with `harm: broken_behavior` or
        `security_or_data` (explicit repository `MUST`/`NEVER` rules or hard
        CLI/wire/API contracts, even on `pre_prod` code),
      - `harm: broken_behavior` with `reach: production` or `fix_later: costly`,
      - `kind: design` with `fix_later: costly` (wrong service ownership, wrong
        permission boundary, workaround-around-wrong-layer glue, or
        unacknowledged reversal of a recent contract that is expensive to
        untangle later), or
      - multiple `broken_behavior` bugs in `pre_prod` code that show the change
        is not ready yet.
   5. **`defer`** if `harm: minor`, `fix_later: easy`, and `kind` is not
      `rule_violation` (list explicitly as deferred rather than dropping
      silently).
   6. **`follow_up`** for every remaining kept finding (including `kind: design`
      with `fix_later: easy`, `kind: rule_violation` with `harm: minor`,
      isolated `easy` `broken_behavior` bugs in `pre_prod` or
      `internal_or_test` code, and `proof: uncertain` findings).
   Map the buckets to the overall readiness verdict: `Fix before shipping` when
   at least one `fix_before_ship` finding exists, `Needs discussion` when no
   `fix_before_ship` finding exists and at least one `follow_up` finding
   exists, and `Ready to ship` when only clean passes or `defer` items remain.
5. Report pinned base SHA, snapshot identity and any drift, passes and
   reviewers run, clean passes, revert-check and command results, unverified
   surfaces with blockers, overall readiness verdict (`Ready to ship`, `Fix
   before shipping`, or `Needs discussion`) with which synthesis rules fired,
   and all kept findings grouped by coordinator bucket (`bucket`, tags
   `kind`/`harm`/`reach`/`fix_later`/`proof`, `path:line`, `introduced` or
   `inherited` with source commit, verification details, impact, smallest fix).
6. Propose one disposition per `fix_before_ship` and `follow_up` finding: apply
   local edits after user approval, publish via `pr-feedback` (when installed,
   or after showing exact content and getting explicit approval), or record an
   explicit deferral. When a `fix_before_ship` or `follow_up` design finding
   contradicts a ticket's or prompt's suggested remediation, pause and present
   the boundary trade-off to the user before shipping. List any unaddressed
   `defer` items explicitly. When applying fixes for sanitization, secret
   redaction, or fail-closed parsing, enforce the invariant at the shared
   boundary or sweep every sibling sink and decoder. After a substantial fix
   pass (touching shared helpers, changing contracts, or editing several
   hundred lines) or a CI workaround that modifies a reviewed fix, run a blind
   fresh-context review on that delta (omitting prior verdicts and closure
   prompts) before shipping or marking a PR ready. Say plainly when clean
   without inventing nits.
