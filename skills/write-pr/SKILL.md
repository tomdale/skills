---
name: write-pr
description: >
  Write or update a GitHub pull request title and description with scannable
  narrative prose, verified GitHub diff links, Linear ticket references, and
  CI-gap verification notes. Use before opening any GitHub PR or writing or
  editing a PR title or description by any tool (gh pr create, gh pr edit, PR
  approval cards, web UI, or API).
---

# Write PR

Draft a concise GitHub pull request title and scannable Markdown body anchored
to the PR's base branch. Draft the title and body with the prose-writing model
when available.

## Precedence

This skill defines the user's preferred PR title and description structure.
When a repository PR template asks for generic `## Summary` or `## Test plan`
boilerplate, follow this skill's structure while keeping any mandatory
repository compliance fields (such as legal checkboxes, security attestations,
or required metadata headers).

## Stacked PRs

When the PR is in a `gh stack` stack or its base is another PR's branch, also
load `$tdx:stacked-prs` and follow its `"Opening and describing a layer's PR"`
rules. Pass `--base <base>` to `branch-context.sh`, describe only this layer
against its base, and omit stack-placement boilerplate (GitHub's stack UI shows
membership and position).

## Preparation

1. Run `../../scripts/branch-context.sh` (resolved relative to this skill
   directory, with `--base <branch>` for a stacked PR) when branch context is
   not already available. It prints commits, changed files, `github_repo`,
   `head_sha`, open PR metadata, verified Vercel preview deployment URLs when
   available, and precomputed `#diff-<sha256>` anchors.
2. Read the full text of commit messages on the branch, surrounding
   implementation context, and the diff relative to the PR base branch.
3. Load and follow `$tdx:narrative` for audience anchoring, conceptual prose,
   section structure, and style.

## Title and opening

- Provide a concise, specific PR title reflecting the overall change relative
  to the PR base branch.
- Keep the title separate from the body, and start the body directly with the
  bare 1–2 sentence opening paragraph (no `# H1` heading and no `## Summary`
  wrapper).

## GitHub diff links

Hyperlink conceptual phrases in prose directly to the relevant changed files
using the precomputed `#diff-<sha256>` anchors from `branch-context.sh` (or
compute SHA-256 of the exact repo-relative UTF-8 path with no leading slash and
no trailing newline; hash the destination path for renames and the original
path for deletes). Never guess or invent a hash.

Choose the URL target based on PR state:

- Existing PR:
  `https://github.com/<owner>/<repo>/pull/<number>/files#diff-<sha256>`
- Unopened PR (no PR number yet):
  `https://github.com/<owner>/<repo>/compare/<base>...<head>#diff-<sha256>` for
  diff hunks, or
  `https://github.com/<owner>/<repo>/blob/<head-sha>/<path>` for durable file
  links
- Directories (which have no `#diff-` anchor):
  `https://github.com/<owner>/<repo>/tree/<head-branch>/<dir>`

## Preview deployment links

- When `branch-context.sh` prints a `== vercel preview deployments ==` section
  and the diff changes user-visible routes, pages, docs, or UI, include deep
  links to specific examples of those changes on the preview deployment (link
  to the affected pages, routes, sections, or anchors, using the root URL only
  when the change lives on the landing page).
- In multi-project repositories, match each changed surface to its Vercel
  project using the `root_directory` column printed by `branch-context.sh`.
- Prefer the stable git-branch preview URL when available so PR description
  links reflect follow-up commits; never guess or construct a preview hostname.
- Skip preview links when `branch-context.sh` finds no verified preview URL or
  when the diff touches only backend, tooling, or test files with no
  user-visible surface.

## Linear tickets

When a Linear ticket ID is visible in the branch name, issue title, user
request, commits, changed docs, or repository context, include the canonical
uppercase identifier (such as `ABC-123`) in a concise issue/reference line or
naturally in the opening paragraph. Do not invent a Linear ticket ID or force
one in when none is relevant.

## Verification and gaps

Omit a testing or verification section when automated CI checks already tell
the whole story. Do not repeat passing unit test counts, linter runs, or
type-checks that CI displays.

Include a `## Verification and gaps` (or `## Verification`) section only when
there is information CI cannot show:

- Mock boundaries or unverified surfaces (unshipped backend endpoints, missing
  E2E or staging coverage, platform limits)
- Non-obvious edge cases or invariants covered inside a large test diff
- Manual or real-world checks run outside CI and what they showed
- A copy-pasteable command to exercise the change locally when helpful

## Output

Produce a concise PR title and Markdown PR body ready for whatever tool opens
or updates the PR (saving to a temporary file for `--body-file` when using
`gh`).
