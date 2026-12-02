# review-agent-changes

A quality gate for a batch of agent-generated changes **before you ship it**. It
is an audit of the implementation an agent just produced — not a GitHub PR
review, and not a review of someone else's committed work.

This README is a user guide. The agent-facing instructions live in
[SKILL.md](SKILL.md); the per-topic contracts live in
[lenses/](lenses/). If you are choosing whether to run this skill, read on.

## When to use it

Run this before shipping agent-produced implementation work. It is worth it when
you want a second, systematic pass for:

- behavioral and regression risk, not just "does the test pass"
- tests that only prove the absence of a removed API or mock the wrong layer
- unshipped "compatibility shims" the agent keeps alive for a shape it invented
  earlier in the same session and never merged
- readability and house style vs. the repository's own conventions (not taste)
- safety concerns: destructive ops, security, privacy, concurrency, rollout

Typical invocations:

- "audit these agent-generated changes"
- "review the implementation before shipping"
- "run a change audit on the current branch"
- "look for issues in the current changes before I merge"

**Not** for drafting or posting GitHub review feedback — use the `pr-feedback`
skill for that. And by default the audit never edits your files; only apply
fixes if you explicitly ask.

## What it does

1. **Checks environment health, pins the comparison, and isolates execution.**
   It verifies target commits and disk space up front (and repository archive
   state when GitHub state is involved), avoids whole-tree `git grep` on
   `blob:none` partial clones, records exact base and head SHAs, and runs
   reviewers in `isolated-exec` disposable worktrees (with a dedicated
   `mutating-probe` worktree for revert checks, or `read-only-inspect` for
   static-only lenses) so tests, reproduction harnesses, and revert checks run
   without touching your working tree, shared branches, or external systems.
2. **Reads context and locked dependencies.** Each reviewer reads repository
   guidance (`AGENTS.md`, `CLAUDE.md`, contribution guides, design-system and
   CLI-UX docs), the complete diff, nearby unchanged code, and—when the change
   crosses a package boundary—lockfile-pinned dependency source so every
   reported issue cites local precedent.
3. **Selects and assigns lenses.** It runs the core lenses on any substantive
   change, adds specialist lenses where the diff has a real target, and assigns
   every selected lens (including `readability` and `change-scope`) to a named
   `clean-room` worker when the harness supports workers (or runs sequential
   passes in the current session and discloses the fallback when it does not).
4. **Dispatches, reconciles, and synthesizes.** The orchestrator runs
   independent lenses through `parallel-passes` (or `batch-pipeline` for larger
   panels) with capability roles matched to each bundle, reconciles reported
   issues against the current tip if commits landed mid-audit, deduplicates
   overlapping items as an `adjudicator`, and ranks them as **High / Medium /
   Low**.
5. **Closes with a proposed disposition.** It lists examined clean lenses,
   executed checks and unverified surfaces (including revert-check counts), and
   proposes an explicit disposition for every **High** and **Medium** issue—fix
   after approval, publish to the PR or file a tracked issue after approval, or
   record an explicit deferral.

## The lenses

Core lenses run on any substantive implementation change:

- **Behavior and regression risk** — traces changed behavior through real
  callers, error paths, and state transitions.
- **Readability and house style** — naming, layering, utilities, output, and
  abstractions measured against local precedent.
- **Tests and validation** — when a change adds or modifies tests for a fix or
  behavior change, reverts production hunks in a disposable worktree to check
  whether those tests fail without the change, and flags boundary mocks, CI
  skips, and implementation-detail tests.
- **Change scope** — checks proportionality against the stated goal, diff
  coherence, delivery completeness, and unrelated churn.
- **Documentation and durable context** — flags text that preserves
  implementation-session details over durable runtime or architectural context.
- **Compatibility and cruft** — flags shims protecting unshipped intermediate
  shapes over real consumers.

The specialist lenses are switched on only when the diff touches their domain:
**CLI UX and machine output**, **data safety**, **dependency
boundaries**, **API contracts**, **concurrency and idempotency**, **security and
secrets**, **data policy**, **observability**, **accessibility
and interaction design**, **performance and resource use**, **configuration
and rollout safety**, and **prose and writing style** (READMEs, docs, comments,
help text, changelogs, examples, and model-facing prose).

Overlapping lenses are bundled into one reviewer so a finding is reported
exactly once — `data-safety` and `data-policy` are split by action guardrails vs.
retention/privacy policy, `documentation` and `writing-style` review the same
prose, and `compatibility` decides whether an unshipped shim deserves to exist.

## What you get out

A consolidated report that starts with the base/head SHA comparison and the
selected lenses with their assigned reviewers, then lists issues by priority.
Each issue includes:

- priority and `path:line`
- a concise title
- provenance (`introduced` by this diff or `inherited` from base)
- verification mode (`executed` command and result, or `static` code reading)
- concrete details, local repository precedent, impact, and smallest fix

It ends with clean lenses, executed checks and unverified surfaces (including
revert-check results), and a proposed disposition for every **High** and
**Medium** issue.

## What makes it trustworthy

The skill is deliberately conservative about inventing problems. Findings must
be **traceable to the diff and a real consumer or contract**; generic
best-practice claims with no local precedent, and findings contradicted by an
intentional requirement, are rejected in synthesis. A document-only change gets
documentation and change-scope lenses, not a mechanical pass through concurrency
and performance. A clean result is a valid and expected outcome.
