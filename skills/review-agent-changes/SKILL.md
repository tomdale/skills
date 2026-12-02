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

Protect shared checkouts and external systems while running checks:

- Leave the author's working tree, shared branches, and external systems
  untouched during the audit: do not edit the working tree, commit, push, or
  post to GitHub or issue trackers.
- Run reviewers that execute tests, typechecks, linters, or reproduction
  harnesses in `isolated-exec` (a disposable detached Git worktree at
  `<head-sha>` with any uncommitted diff and untracked files applied, or a
  scratch copy when Git history is not needed; remove it when done). Run
  static-only lenses in `read-only-inspect`.
- For any change that adds or modifies tests for a fix or behavior change, run
  a revert check inside a dedicated `mutating-probe` disposable worktree
  (exclusively owned by that reviewer and deleted afterward). Revert only the
  production hunks to `<base-sha>` while keeping test changes intact—using
  `git checkout <base-sha> -- <prod-paths>` for separate files, or a selective
  hunk revert when tests and production code share a file. Run the added or
  modified tests and record how many fail by name. When a meaningful revert
  check cannot run (for example, a bug fix without added or updated tests, or a
  blocked local suite), state why it did not run.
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

Dispatch independent selected lenses with `parallel-passes` (usually two to
four bundled reviewers), or `batch-pipeline` when more than four independent
reviewers are needed. Assign every selected lens—including `readability` and
`change-scope`—to a named `clean-room` worker rather than deferring lenses to
the parent session.

Match worker roles to the lens bundle:

- `precision-reviewer`: `behavior`, `tests` (with `mutating-probe` for revert
  checks), `concurrency`, `security`, `api-contracts`, `data-safety`, and
  `performance` (`isolated-exec` when commands run).
- `systems-reviewer`: `readability`, `change-scope`, `compatibility`,
  `dependency-boundaries`, `data-policy`, `configuration`, `cli-ux`, and
  `accessibility`.
- `fast-worker`: narrow `documentation` and `writing-style` passes
  (`read-only-inspect`).
- `vision-reviewer`: rendered UI or screenshot checks when UI changes are
  verified visually.
- `adjudicator`: the parent session synthesizing reports, reconciling severity
  thresholds, and making any shipping recommendation. Map reviewer severity
  labels onto any user-stated shipping condition explicitly (for example, do
  not treat an item labeled `substantive` as clear under a "no substantive
  issues" rule because the reviewer also wrote "not blocking"); ask the user
  when labels disagree with the threshold.

Bundle lenses that share surface area onto one reviewer so workers do not
re-read the same files and file look-alike issues. Natural bundles: `behavior`
with `concurrency`; `compatibility` with `api-contracts`; `data-safety` with
`data-policy` and `security`; `accessibility` with `cli-ux`; `documentation`
with `writing-style`, which review the same prose.

Keep every `clean-room` reviewer brief neutral. Supply:

- the pinned base SHA, head SHA, workspace mode and path, and relevant file
  paths;
- the user's stated goal, ticket invariant, explicit user acceptance criteria,
  and applicable repository guidance;
- the selected lens files and explicit scope;
- the isolation rules (no edits to shared checkouts, no commits, no pushes, no
  external writes; run tests and revert checks inside the disposable
  workspace);
- the required report format: priority, `path:line`, provenance (`introduced`
  by this diff or `inherited` from base with the introducing commit when
  known), verification mode (`executed` with exact command and output, or
  `static` code reading), impact, and smallest fix;
- an instruction to write the complete report in the final message and state
  plainly when a lens is clean.

Omit the author's summary, prior conclusions, reported test counts, and
author-written acceptance checklists from reviewer briefs. Reviewers must
derive coverage and correctness from the code, executed checks, and the user's
stated requirements.

If the harness supports workers but not parallel dispatch, run the named
`clean-room` workers sequentially. If the harness has no worker support, review
every selected lens sequentially in the current session (`behavior`, selected
safety and domain specialists, `tests`, `readability`, `compatibility`,
`documentation`, then `change-scope`), list the current session as the reviewer
for each pass, and disclose that independent `clean-room` execution did not
run.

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
