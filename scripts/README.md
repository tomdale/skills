# Scripts

Shared helper scripts for the `tdx` plugin live here.

Use this directory for utilities that are reused across multiple skills. Keep
skill-specific helpers next to the skill unless they are reused elsewhere.

## Current Scripts

- `branch-context.sh`: summarize branch/base context, GitHub repo and open PR
  metadata, verified Vercel preview deployment URLs when available, and
  precomputed `#diff-<sha256>` file anchors for `write-pr`, `narrative`, and
  `ship-pr`; `--base <branch>` sets the base, such as the branch below a
  stacked layer
- `commit-context.sh`: summarize repository instructions and changes before
  committing
- `layout-check.ts`: run deterministic Chromium CDP geometry, typography, and
  pixel-ink checks (`audit`, `inspect`, and `--selftest`) for `design-ui` and
  `eradicate-ui-slop`
- `task_add.js`: append a new task to `.agent/tasks.md`
- `task_get.js`: print the first pending task
- `task_complete.js`: mark the first pending task complete or blocked
- `task_archive.js`: archive a fully completed task file
- `validate-skill-frontmatter.sh`: parse and validate YAML frontmatter across
  every `SKILL.md` under `skills/` and `.agents/skills/` (pass `--self-test`
  to check rejection cases)
