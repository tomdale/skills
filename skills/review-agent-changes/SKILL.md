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

- During the audit, leave the author's working tree, shared branches, and
  external systems untouched: do not edit the working tree, commit, push, or
  post to GitHub or issue trackers.
- Create a disposable detached worktree (`git worktree add --detach <tmp-dir>
  <head-sha>`) so reviewers can run focused tests, typechecks, linters, and
  reproduction harnesses without touching shared checkouts; when auditing
  uncommitted changes, apply the working-tree diff and untracked files into the
  disposable worktree (or use a scratch copy for checks that do not require Git
  history). Give any reviewer that runs a revert check its own dedicated
  disposable worktree so parallel reviewers never inspect a mutated tree.
  Remove every disposable worktree when the audit finishes.
- For any change that adds or modifies tests for a fix or behavior change,
  run a revert check inside a dedicated disposable worktree. Record the
  baseline snapshot first (the tracked diff hash via `git diff <base-sha> |
  shasum -a 256` plus a hash of any copied untracked files). Revert only the
  production hunks to `<base-sha>` while keeping test changes intact—using
  `git checkout <base-sha> -- <prod-paths>` for separate files, or a selective
  hunk revert when tests and production code share a file. Run the added or
  modified tests and record how many fail by name, then restore the production
  files to the reviewed snapshot and verify both the tracked diff hash and any
  untracked files match the baseline (with a clean working tree when auditing
  committed changes). When a meaningful revert check cannot run (for example,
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

When subagents are available, dispatch independent selected lenses in parallel.
Usually dispatch three to six reviewers. Respect the harness's concurrent
worker limit: dispatch larger panels in bounded waves (or use a durable
workflow run when the harness supports one), and retry any launch rejected by a
concurrency cap explicitly so no lens is silently dropped. Wait for workers
through completion notifications or a native wait command (such as
`bb thread wait`)—do not poll in shell `sleep` loops.

When dispatching in parallel, assign every selected lens—including
`readability` and `change-scope`—to a named running subagent so every lens
produces a dedicated report without deferring lenses to the orchestrator.

When the orchestrator holds merge, approval, or publication judgment, run the
orchestrator on a strong reasoning model and keep faster, cheaper models for
bounded read-only fan-out passes. Map reviewer severity labels onto any
user-stated shipping condition explicitly (for example, do not treat a reviewer
item labeled `substantive` as clear under a "no substantive issues" rule
because the reviewer also wrote "not blocking"); ask the user when labels
disagree with the threshold.

Bundle lenses that share surface area onto one reviewer so subagents do not
re-read the same files and file look-alike issues. Natural bundles: `behavior`
with `concurrency`; `compatibility` with `api-contracts`; `data-safety` with
`data-policy` and `security`; `accessibility` with `cli-ux`; `documentation`
with `writing-style`, which review the same prose.

Keep every reviewer brief neutral so each reviewer forms an independent
verdict. Supply:

- the pinned base SHA, head SHA, disposable worktree path, and relevant file
  paths;
- the user's stated goal, ticket invariant, explicit user acceptance criteria,
  and applicable repository guidance;
- the selected lens files and explicit scope;
- the isolation rules (no edits to shared checkouts, no commits, no pushes, no
  external writes; run tests and revert checks inside the disposable worktree);
- the required report format: priority, `path:line`, provenance (`introduced`
  by this diff or `inherited` from base with the introducing commit when
  known), verification mode (`executed` with exact command and output, or
  `static` code reading), impact, and smallest fix;
- an instruction to write the complete report in the final message (never a
  pointer to an earlier block) and state plainly when a lens is clean.

Omit the author's summary, prior conclusions, reported test counts, and
author-written acceptance checklists from reviewer briefs. Reviewers must
derive coverage and correctness from the code, executed checks, and the user's
stated requirements.

If parallel subagents are unavailable, the orchestrator reviews every selected
lens sequentially in its own pass (`behavior`, selected safety and domain
specialists, `tests`, `readability`, `compatibility`, `documentation`, then
`change-scope`) and lists itself as the reviewer for each pass.

## Synthesis

1. Validate every reviewer's final message before counting its lens as
   complete or clean. If a reviewer returned a stub, truncated or garbled
   tokens, or a pointer to an earlier block, read its full transcript first to
   recover the report, and re-dispatch the lens if no complete report exists;
   never report a lens as having no usable findings without opening the
   transcript.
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
