---
name: review-migrations
description: >
  Audit database schema changes, lock behavior, backfills, and deployment
  rollout safety, rehearsing in a disposable database when available. Use for
  targeted migration review or as a specialist pass when changes touch SQL or
  ORM migrations, schemas, indexes, constraints, or backfills.
---

# Review Migrations

Verify that schema changes and data backfills deploy without downtime, long
locks, or unrecoverable data loss. Pin the base and head commit SHAs and
identify the target database engine, version, and migration runner first.

## Deployment Rollout Matrix

Derive reachable live states from the repository's deployment order and score
each state `pass`, `fail`, `unverified`, or `not applicable` with a concrete
reason:

1. **Old application code on new schema** (migration runs before the new binary
   finishes rolling out): require expand-and-contract across separate deploys
   before drops, renames, tightened types, removed enum values, or `NOT NULL`
   additions lacking safe defaults.
2. **New application code on old schema** (app deploys ahead of the migration
   or hits lagging replicas): verify new code tolerates the pre-migration
   schema, or cite the deploy guarantee that excludes this state.
3. **Old and new code during a partial backfill**: confirm both old and new
   readers and writers tolerate partially backfilled rows without corrupting
   data, and verify the chosen synchronization strategy (dual-write, triggers,
   or an idempotent catch-up pass) keeps live writes consistent.
4. **Application rollback after migration ran**: confirm rolling back the
   application binary leaves data readable and writable without a destructive
   down-migration.

## Locks and Backfills

Apply the target engine and version's lock and timeout rules, checking the
traps reviewers commonly miss:

- Concurrent index builds (such as PostgreSQL `CONCURRENTLY`) fail inside a
  transaction block, and many migration runners wrap each file in one.
- A queued `ACCESS EXCLUSIVE` lock stalls every subsequent query behind it, so
  DDL on active tables needs engine-appropriate lock and statement timeouts.
- Backfills must be idempotent (resumable after a crash) and batched with
  throttling rather than updating an unbounded table in one transaction.
- Before adding a unique index or constraint, verify that duplicates are absent
  or handled before the constraint runs.

## Rehearsal in a Disposable Database

When a local or sandbox database runtime is available, rehearse from your own
disposable worktree and point the migration runner explicitly at a disposable
database instance. Never inherit the environment's `DATABASE_URL` or touch a
shared or production database.

1. Run the migration forward against realistic seed data covering pre-migration
   rows and edge cases (NULLs, boundary values).
2. Exercise representative old and new reads and writes across partial-backfill
   and binary-rollback scenarios, and re-run idempotent backfills.
3. Inspect `EXPLAIN` plans for affected hot queries on the **migrated** schema
   before running any down-migration.
4. Run the down-migration if reversible, then delete both the disposable
   database and worktree.

If no disposable database runtime is available, state the exact blocker and
mark findings `static`.

## Output

Report pinned SHAs, target database engine and runner, the rollout-matrix
verdicts, executed rehearsal commands or blockers, and ranked findings
(`path:line`, failure mode, and safe multi-step migration sequence).
