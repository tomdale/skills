---
name: fix-pr-checks
description: Diagnose and fix failing GitHub PR checks for the current branch. Use when CI is red, PR checks are failing, or the user asks to fix checks or pipeline failures.
---

# Fix PR Checks

Use this skill when the relevant source of truth is GitHub CI, not just local
test output.

## Workflow

1. Identify the current PR and confirm the repository is not archived
   (`gh repo view --json isArchived`). Stop before waiting on CI or editing if
   the repository is archived.
2. Inspect check status, noting failing, `skipped`, and `startup_failure` jobs.
3. Pull failed logs for each failing check.
4. Group failures by root cause.
5. Fix the underlying issue locally.
6. Re-run the closest local verification you can.
7. Push the fix (or trigger a rerun when authorized) and monitor the open PR:
   when the harness provides a pull request watch tool, subscribe to check
   failures, completed checks, merge conflicts, reviews, comments, and state
   changes so the session wakes automatically on new failures or settlement.
   When no pull request watch tool is available, re-check PR status directly.

## Core Commands

Find the PR and archive state:

```bash
gh pr view --json number,state,title,headRefName,headRefOid
gh repo view --json isArchived
```

Inspect checks:

```bash
gh pr checks --json name,bucket,state,description,link,workflow
```

Fetch failed logs from a run URL:

```bash
gh run view <run-id> --log-failed
```

If that is sparse, inspect jobs:

```bash
gh run view <run-id> --json jobs
```

## Working Rules

- Group failing checks before treating them as independent, and fix a shared
  root cause before chasing individual symptoms.
- When a CI failure exposes a conflict with an existing shared contract or
  test, align both sides (choose a distinct contract for the PR or update all
  callers intentionally) so shared registrations and callers match, then
  re-verify the affected invariants.
- Map remote failures to local commands whenever possible before editing.
- Treat `skipped` jobs, `startup_failure` runs, non-required test jobs that
  have not finished, and builds configured with `ignoreBuildErrors` as
  unverified—a green summary does not prove changed code passed a check that
  did not run.
- Prefer the harness's pull request watch tool over shell polling or asking the
  user to check back on CI. Avoid unbounded shell `sleep` loops; when no pull
  request watch tool is available, check archive state first and use a bounded
  wait (`gh pr checks --watch` with a timeout or targeted status reads).
- When an unrelated upstream PR blocks CI (such as a `main` fix PR needed
  before rebasing), offer to watch that PR for merge when the harness supports
  PR watches.
- If the failure is infra-only or permission-related, say so quickly alongside
  the exact failing job and error.

## What To Extract From Each Failure

- Category: lint, typecheck, test, build, packaging, deploy, other
- Root cause
- Affected files or modules
- Fastest local verification command

## Good Output

After inspection, summarize:

- which checks are failing
- which ones share a cause
- what you changed
- what you verified locally
- what still requires GitHub to confirm
