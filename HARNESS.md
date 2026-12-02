# Harness Interface

Skills use these terms when spawning workers; each host harness maps them to
native tools and current models.

## Patterns

Pick one pattern per delegated step:

- `single-worker`: one worker for a bounded subtask or single independent check.
- `parallel-passes`: 2–4 concurrent workers on disjoint scopes without
  overlapping edits.
- `cross-model-panel`: 2+ workers from distinct model families on the same or
  overlapping target for high-stakes reviews.
- `batch-pipeline`: more than 4 independent targets or passes, or a staged
  `bulk-finder` → `adjudicator` fan-out with structured per-item output.
- `ownership-handoff`: transfer ongoing work (a branch, PR, or authority
  escalation) to another session with decisions, rationale, user corrections,
  pinned revisions, and scope boundaries.

Across multiple rounds, the `adjudicator` keeps one decision ledger.

## Isolation

Pick one workspace mode; add `clean-room` for fresh context:

- `shared-workspace`: reads and edits the live tree (never run concurrent
  mutating workers on the same files).
- `read-only`: static inspection only; no edits, builds, or test runs.
- `isolated-worktree`: leave the live tree, shared branches, and external
  systems untouched; run checks, builds, or browsers in a disposable workspace
  at the pinned revision (plus uncommitted changes), then delete it.
- `exclusive-worktree`: same as `isolated-worktree`, dedicated to one worker
  that mutates files during verification (such as revert checks or trial
  merges), then deletes it; do not share it across concurrent workers.
- `clean-room`: fresh context with a neutral brief holding only applicable
  inputs, the user's goal, and explicit user criteria (omit parent summary,
  design rationale, prior conclusions, reported counts, and author checklists;
  use a separate checkout when strict blindness matters).

## Roles

- `adjudicator`: synthesis, severity calibration, and merge, approval, or
  publication judgment (strongest reasoning tier; never weaker than its
  workers).
- `precision-reviewer`: correctness, contracts, concurrency, repros, and
  adversarial refutation (frontier coding model, high reasoning).
- `systems-reviewer`: design coherence, abstraction boundaries, architecture,
  UX or policy semantics, and blind rebuilds (frontier synthesis model, high
  reasoning).
- `fast-worker`: bounded mechanical work and narrow checks (fast, low-noise
  model).
- `bulk-finder`: read-only candidate discovery across many targets in a
  `batch-pipeline` (never directly edits, merges, or publishes).
- `vision-reviewer`: rendered screenshots, visual hierarchy, and motion contact
  sheets (frontier vision model).

## Host guarantees

- Workers put their complete report in the final message; the host checks
  output is non-empty and uncorrupted before treating a pass as clean
  (inspecting transcripts or re-running if truncated).
- The host schedules within concurrency limits (queueing, batching, or retrying
  without dropping passes) and waits on native completion signals instead of
  shell sleep loops.
- The host runs requested `clean-room` and `parallel-passes` scopes in named
  workers; if workers, workflow runners, or multiple model families are
  unavailable, run passes sequentially in the current session (or
  single-family), keep the same workspace-isolation rules, and disclose the
  fallback.
- An agent below `adjudicator` tier escalates through `ownership-handoff` or
  asks the user before finalizing merge, approval, or publication decisions
  based on stronger workers' reports.
- Workers and orchestrators publish nothing to external systems without
  explicit user approval of the exact content on an always-visible surface
  (batched where supported).

Keep host-specific tool mappings, model rosters, and scratch or sandbox paths
in one local adapter binding so model or tool changes update only that binding,
not `skills/`.
