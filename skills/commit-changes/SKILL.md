---
name: commit-changes
description: >
  Commit the current work using a repository-aware Git workflow. Automatically
  creates one commit for a coherent change or proposes confirmed logical groups
  when the working tree contains unrelated changes. Use when asked to commit,
  stage and commit, save work, or create commits.
---

Commit the current work without pushing. Read and follow the applicable
repository and project instructions before making any Git decision. Local
`AGENTS.md`, `CLAUDE.md`, and other project-specific instructions override this
skill, including branch, staging, signing, hook, and commit-agent policies.

## Use a Git worker when available

Run `../../scripts/commit-context.sh` relative to this skill directory (passing
the target repo path when needed). Draft commit messages with the prose-writing
model when available, then spawn one fast worker in the live working tree using
`code-committer.md` as its brief (passing any drafted commit message) so the
primary conversation receives a compact result without raw Git transcripts. Run
the workflow directly when the harness has no worker support.

## Workflow

1. Inspect the working tree, index, untracked files, current branch, recent
   commit style, and applicable local instructions.
2. Stop if there is nothing to commit.
3. Decide whether all requested changes form one coherent logical change.
4. If they are coherent, create one commit.
5. If they are unrelated:
   - Return a concise proposed grouping with files and rationale.
   - Ask the user to confirm or adjust the grouping before changing the index.
   - After confirmation, create one commit per approved group.
6. For each commit, stage only files or hunks belonging to that group, and
   review the staged diff before creating the commit. Never use broad staging
   commands such as `git add .`, `git add -A`, or `git commit -am` so unrelated
   work stays unstaged.
7. Follow repository commit conventions. Otherwise write a concise Conventional
   Commit subject in imperative mood, at most 72 characters, and explain what
   changed and why in the body without narrating implementation trivia or
   inventing intent unsupported by the diff.
8. Include a Linear ticket ID when a canonical uppercase identifier (such as
   `ABC-123`) is visible in the branch name, issue title, user request,
   existing commits, changed docs, or repository context. Keep it in the
   subject when it fits naturally; otherwise add a `Linear: ABC-123` trailer in
   the commit body. Omit a ticket ID when none is relevant.
9. Keep staged and unstaged changes outside the approved group intact. Isolate
   each subsequent group carefully before staging the next commit.
10. Do not push, amend existing commits, or modify files during commit work
    unless local instructions or the user explicitly require it.
11. Return only a compact summary: outcome, commit SHA and subject for each
    commit, final working-tree status, and concise errors or ambiguities.

When a worker reports an ambiguity, conflict, or grouping proposal, bring only
that concise information to the user. Omit raw Git output unless needed to
explain a failure.
