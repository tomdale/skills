---
name: deep-audit
description: >
  Run an exhaustive, adversarial multi-model audit with independent
  falsification for high-stakes PRs, releases, or subsystems. Run when the user
  asks for a deep audit, adversarial review, or spare-no-expense sign-off, and
  proactively suggest running it on security-critical, data-critical, or
  release-blocking changes when the user has not asked for one.
---

# Deep Audit

Find subtle, high-impact defects by combining independent finders across
multiple model families with a separate adversarial verification phase that
tries to disprove every provisional `High` and `Medium` finding before
adjudication.

Keep live working trees, shared branches, and external systems untouched. Give
each worker that runs commands its own disposable worktree and delete it
afterward. Run untrusted code or reproductions only inside an isolated sandbox
without host credentials, shared services, or unrestricted network; otherwise
verify statically and disclose the blocked execution.

## Prepare

1. Pin exact commit SHAs (or `<base-sha>`..`<head-sha>` for a diff) and list
   the target files, packages, or entry points.
2. State the failure stakes explicitly (data loss, auth bypass, silent
   corruption, downtime, irreversible migration) and any non-goals so workers
   concentrate depth where risk lives.
3. Read repository instructions (`AGENTS.md`, `CLAUDE.md`) and lockfile-pinned
   dependency sources where audited code crosses package boundaries.

## Phase 1: Divergent Multi-Model Finders

Dispatch independent fresh-context finders in parallel across at least two
distinct model families. Add domain-focused finders for architecture,
migrations, or security when the audited surface covers those domains (using
`review-architecture`, `review-migrations`, or `review-security` when
installed). If only one model family is available, run distinct role-focused
finders and disclose the single-family fallback.

Give every finder a blind brief: pinned SHAs, scope, failure stakes, and
repository instructions, with no author narrative and no output from other
finders. Require every candidate finding to name `path:line`, a provisional
severity (`High`, `Medium`, `Low`) with rationale, the exact trigger sequence,
and the invariant broken.

## Phase 2: Adversarial Falsification

Never report raw finder output as confirmed. For every provisional `High` and
`Medium` finding, run an independent fresh-context verifier on a strong coding
model from a different model family than the finder.

Instruct each verifier to try to disprove the claim:

1. Trace live callers, configs, guards, and dependency behavior to verify
   reachability.
2. When feasible inside an isolated sandbox, write and run a minimal
   reproduction test or script in a dedicated disposable worktree at the pinned
   SHA.
3. Return one verdict: `confirmed (reproduced)`, `confirmed (static proof)`,
   `disputed` (with the unverified code path or runtime blocker), or
   `falsified` (with the code path that refutes it).

If the harness has no independent fresh-context workers, run finders and
verification sequentially and label every candidate unverified. Whenever a
verifier from a different model family cannot run, disclose the missing
cross-family check, label affected candidates unverified, and do not claim
deep-audit sign-off or submit a `REQUEST_CHANGES` PR review from them.

## Phase 3: Adjudication

Synthesize all finder reports and verifier verdicts in the strongest reasoning
model, keeping one decision ledger across rounds. Confirm every worker returned
a complete report before closing a phase. Drop falsified candidates (recording
the dropped count), merge duplicates, note independent multi-model agreement,
and rank confirmed findings by severity, exploitability, and blast radius.

## Output

Report:

- pinned SHAs, audited scope, and model families used in each phase;
- confirmed `High` and `Medium` findings ranked by severity, each with
  `path:line`, agreement count, finder and verifier model families,
  reproduction command or static proof, impact, and minimal safe fix;
- disputed items, unverified `Low` candidates, and blocked checks with their
  exact blockers, plus the count of falsified candidates dropped;
- proposed disposition for every confirmed `High` and `Medium` finding (local
  fix after edit approval, GitHub feedback via `pr-feedback` when installed or
  after showing exact content and getting explicit approval, or recorded
  deferral).
