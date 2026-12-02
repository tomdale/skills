---
name: review-agent-changes
description: Audit a batch of agent-generated changes through parallel, context-sensitive review lenses. Use before shipping agent-produced implementation work to find behavioral, validation, readability, safety, and repository-convention issues.
---

# Review Agent Changes

Audit a completed batch of agent-generated changes before shipping. This audit
evaluates the current branch's agent-produced implementation against its base
revision; it is not a GitHub PR review and does not review another author's
committed work.

Use `pr-feedback` to draft or post GitHub review feedback. Keep the author's
working tree, shared branches, and external systems untouched during the audit;
apply fixes or publish follow-ups only after the audit finishes and the user
approves them.

## Preparation

1. Run a quick environment check before reading code or spawning reviewers:
   resolve the target base and head refs locally (preferring the branch merge
   base or repository default branch via `git rev-parse <base-ref> <head-ref>`),
   check free disk space (`df -h .`), and—when GitHub state is involved—check
   `gh repo view --json isArchived` so the audit does not wait on checks or
   propose writes against an archived repository. On `blob:none` partial
   clones, scope `git grep` to specific changed paths or use `gh search code`
   so searching does not fetch large packs into disk.
2. Pin those exact resolved base and head commit SHAs before reading code, and
   state both commits in every reviewer brief and in the final report.
3. Read applicable repository guidance before reviewing: `AGENTS.md`,
   `CLAUDE.md`, contribution guides, package-local instructions, and relevant
   design-system or CLI-UX references.
4. Read the complete diff and enough nearby unchanged code to understand local
   patterns and real consumers. When changed code crosses a package boundary,
   inspect the dependency source at the exact version pinned in the lockfile.
   Inspect tests, configuration, package metadata, release notes, and
   generated-file rules when the diff touches them.
5. Select the core and specialist lenses below. Each selected lens must have a
   meaningful target in the diff.

## Isolation and Execution

Leave the author's working tree, shared branches, and external systems
untouched during the audit: do not edit the working tree, commit, push, or post
to GitHub or issue trackers.

- Run lenses that execute tests, typechecks, linters, or repro harnesses in
  `isolated-worktree` with uncommitted and untracked changes copied in (a
  scratch copy is fine when Git history is not needed). Run static-only lenses
  in `read-only`.
- For any change that adds or modifies tests for a fix or behavior change, run
  a revert check in an `exclusive-worktree`: revert only production hunks to
  `<base-sha>` while keeping test changes intact (even when tests and
  production share a file), run the added or modified tests, and record how
  many fail by name. When a meaningful revert check cannot run (for example,
  a bug fix without added or updated tests, or a blocked local suite), state
  why it did not run.
- When a test suite or reproduction command cannot run locally, report that
  command as not run alongside the blocker, and report any static code
  inspection separately.

## Lenses

Run all core lenses (`behavior`, `readability`, `tests`, `change-scope`,
`documentation`, and `compatibility`) for substantive implementation changes.
Add specialist lenses when the diff has a meaningful target. Read each selected
lens file before reviewing or delegating it.

| Lens | Use when | Reference |
| --- | --- | --- |
| Behavior and regression risk | Any substantive behavior change | [lenses/behavior.md](lenses/behavior.md) |
| Readability and house style | Any substantive implementation change | [lenses/readability.md](lenses/readability.md) |
| Prose and writing style | READMEs, docs, comments, help text, changelogs, examples, or model-facing prose | [lenses/writing-style.md](lenses/writing-style.md) |
| Tests and validation | Tests or validation claims are affected | [lenses/tests.md](lenses/tests.md) |
| Change scope | Any shippable change; checks diff coherence, delivery completeness, churn, and abandoned work | [lenses/change-scope.md](lenses/change-scope.md) |
| Documentation and durable context | Documentation, comments, help text, examples, changelogs, or model-facing guidance | [lenses/documentation.md](lenses/documentation.md) |
| Compatibility and cruft | Compatibility branches, fallbacks, aliases, adapters, normalization, or legacy shapes | [lenses/compatibility.md](lenses/compatibility.md) |
| CLI UX and machine output | Commands, prompts, confirmations, help, `--json`, agents, stdout/stderr, output managers | [lenses/cli-ux.md](lenses/cli-ux.md) |
| Data safety | Archive, delete, remove, revoke, purge, migration, retention, or restore guardrails | [lenses/data-safety.md](lenses/data-safety.md) |
| Dependency boundaries | Cross-layer imports, utilities, adapters, packages, shared modules | [lenses/dependency-boundaries.md](lenses/dependency-boundaries.md) |
| API contracts and compatibility | Public handlers, clients, schemas, SDKs, serialized data, pagination, idempotency | [lenses/api-contracts.md](lenses/api-contracts.md) |
| Concurrency and idempotency | Async mutations, retries, queues, jobs, locks, shared state | [lenses/concurrency.md](lenses/concurrency.md) |
| Security and secrets | Auth, authorization, tokens, redirects, input, network, permissions | [lenses/security.md](lenses/security.md) |
| Data policy | Retention, archival, deletion, export, restoration, privacy, deliberate lifecycle transitions | [lenses/data-policy.md](lenses/data-policy.md) |
| Observability | Telemetry, logs, metrics, tracing, alerts, error context | [lenses/observability.md](lenses/observability.md) |
| Accessibility and interaction design | UI components, forms, keyboard flows, focus, screen-reader behavior, motion | [lenses/accessibility.md](lenses/accessibility.md) |
| Performance and resource use | Queries, loops, pagination, payloads, caching, hot paths | [lenses/performance.md](lenses/performance.md) |
| Configuration and rollout safety | Feature flags, environment variables, defaults, migrations, rollout | [lenses/configuration.md](lenses/configuration.md) |

For a documentation-only change, select documentation and change focus, plus
any directly relevant lens; do not mechanically run concurrency or performance.
A clean lens is a valid result.

## Parallel Dispatch

Dispatch selected lenses with `parallel-passes` (2–4 bundled `clean-room`
workers), or `batch-pipeline` when more than 4 independent lens passes are
needed. Assign every selected lens—including `readability` and `change-scope`—
to a named `clean-room` worker rather than deferring lenses to the parent
session.

Role mapping:

- `precision-reviewer`: `behavior`, `tests` (`exclusive-worktree` for revert
  checks), `concurrency`, `security`, `api-contracts`, `data-safety`,
  `performance` (`isolated-worktree` when commands run).
- `systems-reviewer`: `readability`, `change-scope`, `compatibility`,
  `dependency-boundaries`, `data-policy`, `configuration`, `cli-ux`,
  `accessibility`.
- `fast-worker`: narrow `documentation` and `writing-style` (`read-only`).
- `vision-reviewer`: rendered UI or screenshot checks.
- `adjudicator`: parent session synthesizing reports, reconciling severity
  thresholds, and making any shipping recommendation. Map reviewer severity
  labels onto user-stated shipping conditions explicitly (do not treat an item
  labeled `substantive` as clear under a "no substantive issues" rule because
  the reviewer also wrote "not blocking"); ask when labels disagree with the
  threshold.

Bundle lenses sharing surface area so workers do not duplicate work (`behavior`
+ `concurrency`; `compatibility` + `api-contracts`; `data-safety` +
`data-policy` + `security`; `accessibility` + `cli-ux`; `documentation` +
`writing-style`).

Each `clean-room` brief supplies: pinned base and head SHAs, workspace mode and
path, relevant file paths, user goal and explicit user acceptance criteria,
repo guidance, selected lens files, and required output fields (priority,
`path:line`, provenance `introduced`/`inherited`, verification mode
`executed`/`static`, impact, smallest fix, or explicit clean verdict). Omit
author summaries, prior conclusions, reported test counts, and author-written
checklists.

If the harness supports workers but not parallel dispatch, run the named
`clean-room` workers sequentially. If the harness has no worker support, run
each selected lens sequentially in the current session (`behavior`, safety and
domain specialists, `tests`, `readability`, `compatibility`, `documentation`,
`change-scope`), list the current session as reviewer, and disclose that
`clean-room` execution did not run.

## Synthesis

1. Confirm every worker returned a complete, uncorrupted report (per the
   harness contract) before counting its lens as complete or clean.
2. If commits landed on the branch while reviewers ran, reconcile findings
   against the current head SHA and re-verify every `High` issue directly on
   the current head before reporting.
3. Deduplicate overlapping issues, mark independent multi-reviewer agreement,
   and keep the clearest reproduction or code reference.
4. Reject speculative claims, generic best-practice opinions lacking local
   precedent, and complaints contradicted by an intentional requirement.
5. Classify surviving issues by priority:
   - High: likely correctness, safety, contract, or architectural-boundary harm
     that blocks shipping.
   - Medium: material maintainability, UX, validation, or convention defect
     with a clear narrow fix.
   - Low: bounded improvement that should not delay shipping.
6. List every examined clean lens explicitly alongside the reviewer that
   checked it.
7. Separate required fixes from optional follow-ups without expanding scope
   into broad refactoring.

## Output and Disposition

Start with the base/head SHA comparison, the selected lenses with their
assigned reviewers, and any branch drift reconciled during the audit. List
issues by priority. Each issue includes:

- priority and `path:line`;
- a concise title;
- provenance (`introduced` or `inherited`, with commit when inherited);
- verification mode (`executed` command and result, or `static`);
- concrete details, local repository precedent, impact, and smallest fix.

End with clean lenses, executed checks and unverified surfaces (including
revert-check results), and a proposed disposition for every `High` and `Medium`
issue so none close as unactioned chat prose:

- apply the fix on the branch after the user approves edits;
- publish the issue to the PR via `pr-feedback` or file a tracked issue after
  the user approves publication;
- record the user's explicit deferral and reason.

Say plainly when the audit is clean without inventing nits.
