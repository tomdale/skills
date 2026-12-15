---
name: ship-pr
description: >
  Branch, commit, push, and open a GitHub pull request for the current work.
  Use when asked to ship a PR, open a PR for current work, commit and push
  changes, or turn the current branch or worktree into a GitHub pull request.
---

Perform an end-to-end Git shipping workflow for the current repository: inspect
repository state, verify changesets, ensure a suitable feature branch, commit
uncommitted changes via `$tdx:commit-changes`, push to origin, draft the PR
title and description via `$tdx:write-pr`, and open or publish the GitHub PR.

## Precedence

This skill is the user's preferred end-to-end shipping workflow. When a
repo-local workflow guide conflicts with this skill, follow this skill while
honoring mandatory repository requirements (such as protected branches, commit
signing, changeset prerequisites, approval gates, and visible commit
conventions). When repository, harness, or user instructions specify a PR
approval or publishing workflow, follow those instructions in step 8 in place
of the default `gh pr` browser commands below.

## Workflow

1. **Inspect branch context:** resolve `../../scripts/branch-context.sh`
   relative to this skill directory and run that absolute path in a single tool
   call (from the target repo or passing the repo path). Stop only when the
   working tree is clean, the index is clean, and there are no commits ahead of
   the base branch. If commits are ahead of base with no uncommitted changes,
   skip directly to push and PR steps.
2. **Stacked PRs:** when the branch is a layer of a GitHub stack (tracked by
   `gh stack`, built on another PR's head branch, or the user asks to stack
   it), load `$tdx:stacked-prs`, follow its `"Opening and describing a layer's
   PR"` rules, and rerun `branch-context.sh --base <base>` so commits, diff
   anchors, and `--base` target the parent layer.
3. **Changesets:** confirm that the changed package or workspace participates
   in Changesets (through repository docs, changeset config, existing
   changesets for that package, or package metadata) before creating or
   requiring a changeset. Do not infer a changeset solely because a
   `.changeset/` directory exists; ask the user if participation is unclear.
4. **Branch:** if on detached HEAD, `main`, `master`, or the base branch,
   create a short kebab-case feature branch (prefixed with the GitHub username
   when that is local convention) before committing. Keep an existing feature
   branch only when its name fits the work.
5. **Commit:** when uncommitted changes belong in the PR, load and follow
   `$tdx:commit-changes` to stage and commit them (including any relevant
   Linear ticket ID).
6. **Push:** push the current branch with upstream tracking
   (`git push -u origin <branch>`).
7. **Write PR:** load and follow `$tdx:write-pr` using the `branch-context.sh`
   output (`github_repo`, `head_sha`, and `#diff-<sha256>` anchors) to produce
   the PR title and Markdown body.
8. **Publish:**
   - If repository, harness, or user instructions specify a PR approval or
     publishing flow, follow that flow using the title, body, base, and head
     from step 7, showing the user the exact PR content and getting explicit
     approval before publishing directly to GitHub.
   - Otherwise, use the default `gh pr` browser handoff (running `gh pr`
     commands elevated/unsandboxed so they succeed): write the PR body to a
     temporary file and pass it via `--body-file`, always passing explicit
     `--base` and `--head`. Open an existing PR with `gh pr view --web`, or
     launch the new PR form with `gh pr create --web --base <base> --head
     <head> --title <title> --body-file <file>`. If the `--web` command fails,
     stop and report the failure rather than publishing silently. After
     `gh pr create --web` succeeds, treat the browser handoff as complete (do
     not poll for a PR URL, since the user submits the browser form
     asynchronously).
9. **Watch the PR:** after publishing a new PR or pushing commits to an open
   PR, when the harness provides a pull request watch tool, subscribe to check
   failures, completed checks, merge conflicts, reviews, comments, and state
   changes so the session wakes automatically to handle failures or feedback.
   Skip watching when the user asks not to monitor the PR or after a browser
   handoff where no PR URL exists yet.

## Core commands

`<resolved-absolute-path>/branch-context.sh [--base <branch>] [repo-path]`,
`gh auth status`, `gh repo view --json nameWithOwner`,
`gh pr view --json number,state,title,headRefName,url`, `gh pr view --web`,
`gh pr create --web --base <base> --head <head> --title <title> --body-file <file>`,
`git push -u origin <branch>`.

## Report

After publishing or opening an existing PR, report the PR title, PR URL, head
and base branches, and final PR body. After launching the browser form with
`gh pr create --web`, report that the form is open along with the intended PR
title, head and base branches, and final PR body, and note that no PR URL
exists until the user submits the form.
