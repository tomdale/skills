# tdx

My personal agent skills and lightweight workflow helpers. These are written for my own workflow and public by default — you're welcome to reuse them, but I make no promises they fit yours.

## Skills

- [abstraction-boundaries](skills/abstraction-boundaries/SKILL.md) — Find APIs and module boundaries operating at the wrong level of abstraction and refactor them into a cleaner shape.
- [agent-voice](skills/agent-voice/SKILL.md) — Review prose against the writing standard and run the bundled voicecheck command.
- [commit-changes](skills/commit-changes/SKILL.md) — Commit the current work as one coherent change, or propose logical groups when the tree contains unrelated changes.
- [cruft](skills/cruft/SKILL.md) — Audit a codebase for low-value compatibility code, stale defensive layers, and glue that no longer has a real consumer.
- [deep-audit](skills/deep-audit/SKILL.md) — Run an adversarial, multi-model, multi-pass audit with independent falsification for high-stakes PRs, releases, or subsystems.
- [design-ui](skills/design-ui/SKILL.md) — Design UI fitted to its product and content: rank the real content, compose from it, build every state, and verify the render, with references for research, concept exploration, HTML mockups, redesign baselines, and critique.
- [documentation-comments](skills/documentation-comments/SKILL.md) — Write or review documentation comments that explain intent names and types can't express.
- [eradicate-ui-slop](skills/eradicate-ui-slop/SKILL.md) — Remove the content, copy, and structural tells of agent-built UI, with a fast-model checker for source and screenshots.
- [exec-summarizer](skills/exec-summarizer/SKILL.md) — Summarize technical material for an executive reader who wants substance with minimal overhead.
- [fix-pr-checks](skills/fix-pr-checks/SKILL.md) — Diagnose and fix failing GitHub PR checks for the current branch.
- [interactive-shell](skills/interactive-shell/SKILL.md) — Interact with programs that require a real terminal or PTY, like REPLs and prompt-driven CLIs.
- [iterm2-python-api](skills/iterm2-python-api/SKILL.md) — Write and debug iTerm2 Python automation scripts for windows, tabs, sessions, and event handlers.
- [lawyerify](skills/lawyerify/SKILL.md) — Generate a lawyer-oriented Word document overview of the current PR for legal or compliance review.
- [minify-prompt](skills/minify-prompt/SKILL.md) — Compress agent memory and instruction files (CLAUDE.md, SKILL.md, system prompts) for maximum information density.
- [naming-code](skills/naming-code/SKILL.md) — Name types, fields, tables, functions, config keys, flags, and labels by what they hold or do.
- [narrative](skills/narrative/SKILL.md) — Write a clear, scannable narrative explaining a set of code changes, why they exist, and how the pieces fit together.
- [pr-feedback](skills/pr-feedback/SKILL.md) — Draft GitHub PR review comments, get explicit user approval for the exact text, and post approved comments through a pending review.
- [prototyping-ui-motion](skills/prototyping-ui-motion/SKILL.md) — Settle the target and constraints for an animation or interaction, then build a standalone mockup with variants for the user to pick before touching product code.
- [recap](skills/recap/SKILL.md) — Summarize prior Codex work for a directory from local session transcripts.
- [refactoring](skills/refactoring/SKILL.md) — Aggressively refactor TypeScript codebases toward a greenfield-quality module layout.
- [review-architecture](skills/review-architecture/SKILL.md) — Zoom out to critique software architecture, subtraction opportunities, shared boundaries, duplicate mechanisms, structural invariants, and end-to-end failure coherence.
- [review-changes](skills/review-changes/SKILL.md) — Audit local or agent-generated changes before shipping through fresh-context passes and revert-checked test validation.
- [review-migrations](skills/review-migrations/SKILL.md) — Audit database schema changes, locks, backfills, and zero-downtime rollout safety, rehearsing in a disposable database when available.
- [review-pr](skills/review-pr/SKILL.md) — Evaluate someone else's GitHub pull request before deciding on a verdict or handing off comments to `pr-feedback`.
- [review-security](skills/review-security/SKILL.md) — Audit auth, tenancy, untrusted input, webhooks, secrets, and trust boundaries from an explicit entry-point table and concrete exploit paths.
- [stacked-prs](skills/stacked-prs/SKILL.md) — Create, describe, rebase, and merge GitHub stacked pull requests with `gh stack` and the browser form.
- [ship-pr](skills/ship-pr/SKILL.md) — Branch, commit, push, and open a GitHub pull request for the current work.
- [slack-voice](skills/slack-voice/SKILL.md) — Draft or revise Slack messages, thread replies, and channel announcements in a natural, conversational engineering voice.
- [tui-development](skills/tui-development/SKILL.md) — Build, test, and debug terminal user interfaces.
- [vercel-sandbox-work](skills/vercel-sandbox-work/SKILL.md) — Run isolated, reproducible work like benchmarks and test suites on disposable Vercel Sandbox Linux machines, driven remotely from the local machine.
- [verifying-motion](skills/verifying-motion/SKILL.md) — Verify animation work with captured frames, reference comparison, measured motion invariants, and an independent reviewer.
- [walkthrough](skills/walkthrough/SKILL.md) — Guide a user step by step through a set of changes, a pull request, or an area of code in conceptual groups.
- [write-pr](skills/write-pr/SKILL.md) — Write or update a GitHub PR title and description with scannable narrative prose, verified diff links, Linear ticket references, and CI-gap verification notes.

## Install

### Individual skills (any agent)

Use [skills](https://github.com/vercel-labs/skills) to install only the skills you want — it supports Claude Code, Codex, Pi, Cursor, and more:

```sh
# List available skills
npx skills add tomdale/skills -l

# Install specific skills
npx skills add tomdale/skills -s refactoring -s ship-pr

# Install globally instead of project-level, for specific agents
npx skills add tomdale/skills -s refactoring -g -a claude-code -a codex
```

Or symlink a skill directory into your agent's skills path manually:

```sh
ln -s "$PWD/skills/refactoring" ~/.agents/skills/refactoring
```

### Claude Code (all skills)

```sh
/plugin marketplace add tomdale/skills
/plugin install tdx
```

### Codex (all skills)

```sh
codex plugin marketplace add tomdale/skills
codex plugin add tdx@skills
```

### Pi (all skills)

```sh
pi install git:github.com/tomdale/skills
```
