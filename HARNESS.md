# Harness Interface

Skills that delegate work describe *what* needs delegation, *how* to isolate it,
and *what capability* a worker needs without hardcoding host tools, CLI
commands, or model IDs. A host harness—or a user's local harness configuration—
maps these terms to concrete subagent tools, workflow runners, workspaces, and
current models.

Every term is plain English so a skill still runs sensibly when installed on
its own without a local adapter.

## Dispatch patterns

Use one pattern per delegated step:

| Pattern | Topology | Use when |
| --- | --- | --- |
| `single-worker` | One delegated worker | A bounded subtask or single independent check |
| `parallel-passes` | Two to four workers on disjoint scopes | Orthogonal checks or subtasks that run concurrently without overlapping edits |
| `cross-model-panel` | Two or more workers from distinct model families on the same or overlapping target | High-stakes reviews where independent biases reduce blind spots |
| `batch-pipeline` | More than four targets, or a staged finder-to-adjudicator fan-out | Codebase-wide sweeps, multi-PR triage, or bulk mechanical checks needing concurrency pooling and structured per-item output |
| `ownership-handoff` | Transfer ongoing work to a separate session | Handing off a distinct branch, PR, or authority escalation while preserving decisions, rationale, user corrections, pinned revisions, and scope boundaries |

Multi-round iteration uses an `adjudicator` holding a single decision ledger
while dispatching a `single-worker` or `parallel-passes` round as needed.

## Isolation modes

Workspace isolation and context isolation are orthogonal. Pick one workspace
mode and add `clean-room` when independence matters.

### Workspace modes

- `shared-workspace`: The worker reads and modifies the live working tree (for
  example, staging and committing Git changes). Do not run concurrent mutating
  `shared-workspace` workers against the same files.
- `read-only-inspect`: The worker inspects files, diffs, or images without
  editing files or executing repo builds and tests.
- `isolated-exec`: Leave the live working tree, shared branches, and external
  systems untouched. The worker runs tests, builds, reproduction harnesses, or
  browsers inside a disposable workspace (such as a detached Git worktree at
  the pinned revision plus any uncommitted changes) and removes it when done.
- `mutating-probe`: Same as `isolated-exec`, with exclusive ownership by one
  worker because the worker mutates files during verification (such as
  reverting production hunks to test assertions or testing a trial merge).
  Never share a `mutating-probe` workspace across concurrent workers; delete it
  when done.

### Context modifier

- `clean-room`: Start the worker with fresh context and a neutral brief.
  Include only the applicable neutral inputs for the task (such as target
  revisions or paths, repository guidance, the user's stated goal, explicit
  acceptance criteria, or reference and result artifacts). Omit the parent's
  summary, design rationale, prior conclusions, reported counts, and
  author-written checklists. When strict blindness matters, run from a separate
  checkout rather than a directory holding prior notes or edits.

## Capability roles

Skills request a capability role instead of naming a specific model:

| Role | Job | Requirement |
| --- | --- | --- |
| `adjudicator` | Final synthesis, severity calibration, conflict resolution, and merge, approval, or publication judgment | Strongest available reasoning tier; never weaker than any worker feeding it |
| `precision-reviewer` | Correctness, contracts, concurrency, test integrity, executed reproductions, and adversarial refutation | Frontier coding model at high reasoning effort |
| `systems-reviewer` | Design coherence, abstraction boundaries, architecture, UX or policy semantics, and blind rebuilds | Frontier architecture and synthesis model at high reasoning effort |
| `fast-worker` | Bounded mechanical tasks and narrow, low-noise checks (Git commits, instruction checks, rubric linting) | Fast, low-noise model |
| `bulk-finder` | High-throughput read-only candidate discovery across many targets inside a `batch-pipeline` | Inexpensive high-throughput model; candidate generation only, never direct edits, merges, or publication |
| `vision-reviewer` | Evaluating rendered screenshots, visual hierarchy, and motion contact sheets | Frontier vision-capable model |

## Harness responsibilities

The host harness enforces these invariants for every skill that uses this
interface:

1. **Complete output and validation.** Every worker puts its complete report in
   its final message instead of pointing to an earlier block. Before treating a
   worker as complete or clean, the harness checks that the final output is
   non-empty and uncorrupted, inspecting the worker transcript or re-running
   when output is missing or truncated.
2. **Concurrency and waiting.** The harness schedules workers within host
   concurrency limits (queueing, wave-batching, or retrying cap rejections so
   no worker is dropped) and waits on native completion signals instead of
   shell sleep loops.
3. **Run independent passes in workers.** When the harness supports workers,
   every requested `clean-room` or `parallel-passes` scope runs in a named
   worker rather than folding back into the parent session.
4. **Authority floor.** An agent running below `adjudicator` tier does not
   finalize merge, approval, or publication decisions based on stronger
   workers' reports; it escalates through `ownership-handoff` or asks the user.
5. **External-write confirmation.** Workers and orchestrators do not publish to
   GitHub, issue trackers, or other external systems without explicit user
   approval of the exact content on an always-visible surface. Batch related
   items into one approval where the host UI supports it.
6. **Explicit fallback.** When the host harness lacks subagents, workflows, or
   multiple model families, run the requested passes sequentially in the
   current session (or single-family where multi-family is unavailable), keep
   the same workspace-isolation rules, and state the fallback explicitly in the
   report.

## Binding this interface in a harness

To bind this contract in a local environment (for example, in global agent
instructions or a personal adapter skill), map each dispatch pattern to the
host's native primitives, map each capability role to the best currently
available models and reasoning levels, and record any host-specific scratch
paths or sandbox rules in one place. Updating models or host primitives edits
only that binding, not the files under `skills/`.
