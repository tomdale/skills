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

Keep the user's primary working tree, shared branches, and external systems
untouched. On trusted code (same-repository branches in repositories the user
works on, or code the user explicitly trusts for local execution), run tests,
reproductions, and mutating checks sequentially in a dedicated review worktree
(waiting for any background dependency setup, then reverting temporary review
edits and deleting scratch files afterward), or give each concurrent
command-running worker its own disposable worktree and delete it afterward. On untrusted code (all other code, including cross-repository external forks
and unknown external contributors without explicit local-execution trust from
the user), execute any target or dependency code (tests, setup scripts, inline
runtime imports, or unpacked packages) only inside an isolated sandbox without
host credentials, shared services, or unrestricted network; otherwise verify
statically and disclose the blocked execution.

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
repository instructions, with no author narrative, author test claims,
conclusion-seeded questions, prior verdicts, `"no issues found"` triggers, or
output from other finders. Instruct each finder to derive the invariant and
failure paths from the base code and failure stakes before judging the diff,
and to report the files opened outside the diff, invariants tested, and
unverified limits even when clean. Require every candidate finding to name
`path:line`, a provisional severity (`High`, `Medium`, `Low`) with rationale,
the exact trigger sequence, and the invariant broken.

## Phase 2: Adversarial Falsification

Never report raw finder output as confirmed. For every provisional `High` and
`Medium` finding, run an independent fresh-context verifier on a strong coding
model from a different model family than the finder.

Instruct each verifier to try to disprove the claim:

1. Trace live callers, configs, guards, and dependency behavior to verify
   reachability.
2. When feasible, write and run a minimal reproduction test or script at the
   pinned SHA: sequentially in the dedicated review worktree (reverting
   temporary edits and deleting scratch files afterward) or in a disposable
   worktree on trusted code, or inside an isolated sandbox on untrusted code.
   When reproduction is blocked or infeasible, rely on static proof and record
   the blocker.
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
