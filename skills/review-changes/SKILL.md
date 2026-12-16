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
the strongest available model.

Give the Correctness and Tests workers a blind brief: pinned base SHA, snapshot
or worktree path, changed paths, user acceptance criteria, and repository
guidance, omitting author summaries, design rationale, prior conclusions, and
reported test results. Give the Approach and architecture worker the pinned
base SHA, snapshot path, changed paths, user acceptance criteria, the
underlying problem statement, repository and subsystem docs, and recent
`git log` on touched directories, omitting the author's self-justification and
reported test results, and explicitly authorize it to challenge a ticket's or
prompt's suggested remediation.

- **Correctness and contracts:** trace changed code into real callers and
  contracts. Compatibility is owed only to deployed shapes, durable data, or
  resumable in-flight work; shims for unshipped intermediate shapes are cruft.
  Check destructive-operation guardrails (confirmations before mutation,
  dry-run/non-interactive behavior, recovery paths, fail-closed defaults) and
  confirm secrets stay out of logs, errors, tests, and fixtures.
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
  tests). Flag boundary mocks replacing the layer under test, conditional CI
  skips, and tests pinning private details or exact prompt phrasing.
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
   speculative or no-precedent complaints. Check whether two or more issues
   across passes, or iterative fix commits that break adjacent edge cases in the
   same hand-rolled parser, heuristic, or forked module, share one root cause in
   the chosen approach, and elevate that shared cause above its individual
   symptoms.
4. Rank findings `High` (blocks shipping), `Medium`, `Low`, and map severities
   strictly onto user-stated shipping conditions and repository requirements
   (ask when a reviewer's label conflicts with its recommendation). Rank any
   violation of an explicit repository `MUST`/`NEVER` standard or hard contract
   at least `Medium`, and `High` when it affects safety, consent, secrets, or
   exit codes. Rank confirmed wrong product or service boundaries,
   workaround-around-wrong-layer fixes, premature migration-locking contracts,
   and unacknowledged reversals of recent contracts at least `Medium`, and
   `High` when they break real callers or scopes, leak internal implementation
   details into a customer or public contract, or place code in the wrong
   service.
5. Report pinned base SHA, snapshot identity and any drift, passes and
   reviewers run, clean passes, revert-check and command results, unverified
   surfaces with blockers, and ranked findings (`priority`, `path:line`,
   `introduced` or `inherited` with source commit, `executed` command or
   `static`, impact, smallest fix).
6. Propose one disposition per `High` and `Medium` finding: apply local edits
   after user approval, publish via `pr-feedback` (when installed, or after
   showing exact content and getting explicit approval), or record an explicit
   deferral. When a `High` or `Medium` architectural finding contradicts a
   ticket's or prompt's suggested remediation, pause and present the boundary
   trade-off to the user before shipping. List any unaddressed `Low` items
   explicitly as deferred. When
   applying fixes for sanitization, secret redaction, or fail-closed parsing,
   enforce the invariant at the shared boundary or sweep every sibling sink and
   decoder. After a substantial fix pass (touching shared helpers, changing
   contracts, or editing several hundred lines) or a CI workaround that
   modifies a reviewed fix, run a targeted fresh-context review on that delta
   before shipping or marking a PR ready. Say plainly when clean without
   inventing nits.
