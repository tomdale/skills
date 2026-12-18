---
name: pr-feedback
description: >
  Walk a reviewer through PR review findings one issue at a time, each with
  code context, an explanation, an assessment, and a drafted comment, then post
  the approved comments as a GitHub pull request review. Use only when turning
  review findings or notes into GitHub comments or submitting a PR review; use
  review-pr to evaluate a PR first.
---

# PR Feedback

Turn evaluated PR findings or local review notes into GitHub review comments,
one issue at a time. The reviewer (the user) reads each finding with its code
context, explanation, assessment, and drafted comment, then approves, edits,
discusses, or skips it. Post nothing to GitHub until the reviewer explicitly
approves the exact text, targets, and review event.

## Prepare

1. When handed off from `review-pr`, use the canonical PR URL, base repository,
   pinned `baseRefOid` and `headRefOid`, reviewer orientation, `reach`
   classification, findings (with their five factual tags and coordinator
   buckets), verdict rationale, and verification records; otherwise look up the
   PR with `gh pr view`. Verify the PR's current `headRefOid`, open state, and
   `gh repo view <base-repo> --json isArchived`. Keep feedback local on
   archived repositories. When the current `headRefOid` differs from the
   reviewed one, recheck every finding's location against the current diff
   and treat its verification record as stale.
2. Read the diff, surrounding code, relevant tests, existing PR threads, and
   any local review notes. If the PR has not been evaluated yet, run
   `review-pr` when installed (otherwise inspect the diff, callers, and tests
   directly before drafting); use `walkthrough` only to understand changes or
   develop local review notes. When no reviewer orientation was handed off,
   summarize the PR's contract and scope in a few lines.
3. List the candidate findings with one issue per finding. Give each a stable
   slug (the handed-off slug, or a short kebab-case name such as
   `stale-cache-key`) and use that slug through discussion, revision, and
   posting. Split a note that covers unrelated concerns into separate
   findings, because the reviewer decides on each finding separately and each
   approved finding posts as its own comment. When findings come from local
   review notes or `review-changes` (whose buckets are `fix_before_ship`,
   `follow_up`, and `defer`), normalize each finding against `review-pr`'s
   first-match bucket rules (`fix_before_merge`, `follow_up`, `question`)
   before ordering, verification, or presentation, omitting `defer` items
   unless the reviewer explicitly includes them.
4. Order the findings `fix_before_merge`, then `follow_up`, then `question`;
   put `review_body` and cross-cutting approach or boundary findings first
   within each group, followed by anchored findings in diff order. When an
   interactive review card expects `blocking`, `non_blocking`, or `question`,
   map `fix_before_merge` to `blocking`, `follow_up` to `non_blocking`, and
   `question` to `question`. Honor the PR's `reach` classification before
   presenting findings: on `pre_prod` or `internal_or_test` PRs, drop findings
   whose `kind` is not `rule_violation` when they have `harm: minor` or
   describe zero-caller edge cases completely (without folding them into other
   findings) unless the user explicitly asked for an exhaustive pass.

Prepare and present every candidate finding. The reviewer decides on a finding
after reading its four parts.

## Prepare Each Finding

Complete each part of a finding before presenting it:

1. **Orientation:** the file path, the symbol or line anchor, one or two
   plain-English sentences on what this code does and what the PR changed
   here, and the relevant diff or code context. An interactive card that
   fetches code from an anchor displays the context itself; in chat, show the
   hunk or excerpt directly.
2. **Explanation:** for correctness or runtime findings, write a numbered
   step-by-step trace of a concrete scenario in which the issue manifests,
   citing the code path and lines at each step. For approach, boundary, or
   architectural findings (and `question` items), trace the concrete boundary,
   callers, docs, or recent commits that raise the issue and explain why the
   alternative fits.
3. **Analysis and assessment:**
   - the five factual tags (`kind`, `harm`, `reach`, `fix_later`, `proof`),
     coordinator bucket (`fix_before_merge`, `follow_up`, or `question`, mapped
     to `blocking`/`non_blocking`/`question` when the card schema requires it),
     and origin (`introduced` by the PR, or `inherited` from pre-existing
     code);
   - impact: why the issue matters (referencing its tags), or why it is a
     follow-up or caveated;
   - verification: the method (`executed` or `static`), the command and its
     result, the finder model, and for a `fix_before_merge` finding the
     independent cross-family verifier model and outcome, `confirmed` or
     `unverified` (see `Fix-Before-Merge Verification`);
   - the suggested fix or trade-off.
4. **Draft PR feedback:** the exact target and the GitHub-flavored Markdown
   comment body. A `line` target is an inline comment anchored to a diff line
   or range, a `file` target is a file-level comment, and a `review_body`
   target is a paragraph in the general review body for a cross-cutting theme
   without a single anchor. Draft the body with the prose-writing model,
   following `Comment Structure`. When `agent-voice` is installed, configured,
   and permitted for the content, run `voicecheck -` on the body and judge
   each flagged sentence against its standard; otherwise review the prose
   manually and note that `voicecheck` did not run.

## Comment Structure

Apply these formatting rules to drafted review comments:

- Never include a header, title, label, or introductory heading (such as
  `## Review` or `**Summary:**`); begin directly with the review text.
- Open the general review body with one friendly BLUF sentence that states the
  overall disposition and prepares the reader for any feedback below. Stop
  after that sentence unless approved `review_body` findings follow; listing or
  recapping inline comments, file comments, or earlier commits duplicates the
  threads below. Inline and file-level comments open directly with the issue or
  question they address.
- Shape the comment to match the finding type:
  - **Correctness and runtime comments:**
    1. Open with a short, plain-English description of the issue in 1-2
       sentences.
    2. Follow with a terse prose segue (such as "For example:") and a numbered
       step-by-step walkthrough of a concrete failure scenario, citing the
       specific code involved in each step.
    3. Place essential notes, qualifiers, suggestions, or questions in a
       paragraph or list below the walkthrough.
    Skip the walkthrough for purely clarifying questions or single-line
    comments where no failure scenario applies.
  - **Approach, boundary, and architectural comments (`review_body` or
    anchored):**
    1. Lead directly with the architectural ask or design observation in 1-2
       sentences.
    2. State the concrete impact (wrong service ownership, leaked internal
       detail, broken callers or scopes, migration debt, or conflict with
       recent commits) with links to the code, callers, or docs.
    3. Propose the concrete alternative boundary or ask the clarifying question
       about constraints, omitting a step-by-step runtime walkthrough.
- Format file paths and symbol references as clickable Markdown links to the
  exact commit blob and line range, such as
  ``[`fn`](https://github.com/<org>/<repo>/blob/<sha>/<path>#L10-L20)``, to
  reduce path noise and let the reader navigate straight to the code.
  Percent-encode parentheses and brackets in route paths (`(dir)` as `%28dir%29`,
  `[param]` as `%5Bparam%5D`) so Markdown links parse cleanly, and verify every
  path and line number against the target commit.
- Omit ephemeral CI check outcomes (such as cancelled or superseded runs) from
  permanent GitHub review comments; discuss CI only when a failure exposes a
  defect in the change.

Good comments:

- Cite specific code and behavior.
- Frame concerns, where appropriate, as a suggestion or clarifying question. For
  example, prefer "Could we derive this from the raw trigger text so unfurl
  metadata cannot authorize a URL?" over "Please derive this from the raw
  trigger text."
- Ask the contract, ownership, lifecycle, state, failure-mode, or test-coverage
  question that the code raises.
- Explain why the question matters without overstating certainty.
- Tag people exactly as the reviewer asks.

Avoid:

- Vague architectural discomfort without code evidence.
- Nitpicks unless they point at a real modeling or maintainability issue.
- Rephrasing local environment workarounds as verification instructions.

## Fix-Before-Merge Verification

Every `fix_before_merge` finding has a cross-family verification record for the
current `headRefOid`: the model family that raised it, the independent
fresh-context verifier from a different model family, and the outcome. A record
handed off from `review-pr` for the same `headRefOid` is current. For a
`fix_before_merge` finding from local review notes, a single-family review, or a
stale head SHA, run the verifier before presenting the finding, in parallel
with drafting the other findings:

1. Instruct the verifier to try to disprove the claim or challenge its five
   tags: for bug, security, or rule-violation claims, check live callers, repo
   `MUST`/`NEVER` rules, inherited baseline behavior, and runtime paths (with
   an isolated sandbox or worktree reproduction when feasible); for design or
   boundary claims, check whether real constraints (ACL, topology, callers, or
   settled decisions) require the PR's shape, whether the proposed alternative
   works against live callers and sibling services, and whether `fix_later` is
   genuinely `hard_to_undo` or `costly` rather than `easy`.
2. Drop a refuted finding. When verification downgrades a finding's tags or
   disproves `introduced` origin, re-run `review-pr`'s complete first-match
   rules and use whichever outcome they select (including `fix_before_merge` or
   Drop).
3. If the harness cannot run an agent from a different model family, keep the
   finding in `fix_before_merge` with verification outcome `unverified` and
   disclose the missing check.

Verify a finding the same way when the reviewer elevates it to
`fix_before_merge` (`blocking`) during the session.

## Present Findings

Start the review session with the PR link, the reviewer orientation (the PR's
contract and scope), and the pinned `headRefOid`.

When the harness provides an interactive PR review card that accepts findings
one at a time:

1. Draft the findings in presentation order and send each one to the card as
   soon as its four parts are complete, so the reviewer can read, inspect the
   code, edit, and decide on the first finding while the others arrive.
2. Finalize the card with the draft opening sentence and the recommended review
   event once every finding is in the card (or finalize directly with zero
   findings when none apply).
3. When the reviewer sends discussion notes or revision requests, investigate
   each one against the code (rerunning the check or the verifier when the
   claim is disputed) and reply directly on the discussed finding. Revise the
   parts the investigation changes, or mark the finding withdrawn with the
   reason when the investigation disproves it. Submit only the changed
   findings back to the active review session, so the reviewer's decisions on
   every other finding are intact.

When the harness has no interactive PR review card, present one finding per
message with all four parts in full, including the diff hunk or code excerpt,
and end the message by asking the reviewer to approve, edit, discuss, or skip.
Wait for the reviewer's response before presenting the next finding. After the
last finding, show the draft opening sentence and the recommended review event.

A comment body the reviewer edits is approved text; post it verbatim. When you
change a comment body, anchor, or target, ask the reviewer to approve the
changed finding.

## Review Event and Body

Build the review body from one opening sentence (following `Comment Structure`)
and each approved `review_body` finding. Place each cross-cutting concern in
its own `review_body` finding. A review with zero findings, including a
re-review `APPROVE`, consists of that single opening sentence and the review
event.

Recommend one deterministic default review event from the approved findings and
their tags, preserving the `review-pr` verdict unless the reviewer's decisions
change the applicable findings:

- `REQUEST_CHANGES` when at least one approved finding is `fix_before_merge`
  and every approved `fix_before_merge` finding has a `confirmed` cross-family
  verification record for the current `headRefOid`.
- `COMMENT` when any approved `fix_before_merge` finding is `unverified`, or
  when there are approved `follow_up` or `question` findings and no approved
  `fix_before_merge` finding.
- `APPROVE` when there are no approved `fix_before_merge`, `follow_up`, or
  `question` findings.
- `PENDING` to save the comments as a pending review on GitHub, which the
  reviewer finishes and submits there. Recommend it when the reviewer asks to
  finish in GitHub, or to hold a review until cross-family verification runs.

As an explicit human reviewer override, note that `APPROVE` with comments or
`COMMENT` can fit a high-trust team when every approved `fix_before_merge`
finding is confirmed and has `fix_later: easy`, or when only `follow_up` or
`question` items remain; do not suggest approving over `hard_to_undo` or live
`security_or_data` findings.

## Post

Post approved comments as one GitHub PR review; create standalone PR comments
only when the reviewer explicitly asks.

1. Confirm every finding has a decision: approved, skipped, or withdrawn. Ask
   about each undecided finding.
2. Show the submission plan: the destination PR, the review event, every
   approved comment with its target, anchor, and exact body, the exact review
   body, and (for `REQUEST_CHANGES`) the finder and verifier model families
   and verification summary for each `fix_before_merge` finding. Write to GitHub only
   after the reviewer explicitly approves that exact destination, event,
   comment set, anchors, and body. When a finalized review card shows the
   plan, the reviewer's approval in the card approves it. Post the event,
   summary, comment bodies, and decisions the card returns.
3. Verify the PR's current `headRefOid`, open state, and archived status
   immediately before the first write. If the head changed since review,
   recompute the affected anchors, show the updated placements, and ask for
   approval of the updated plan. If the PR is closed or merged or the
   repository is archived, keep the feedback local and report it.
4. Inspect the authenticated reviewer's existing pending reviews on the PR.
   GitHub allows one pending review per reviewer per PR, so when a pending
   review exists that this session did not create, show its comments and ask
   the reviewer how to proceed before writing. Never silently adopt or submit
   unrelated draft comments.
5. Compute GitHub diff positions from the aggregate PR diff
   (`gh pr diff --patch` at the verified `headRefOid`).
6. Execute the approved plan exactly:
   - A plan with only `line` and `review_body` targets goes in one request to
     the GitHub REST review creation endpoint (`commit_id`, `event`, `body`,
     `comments`); omit `event` for `PENDING`.
   - A plan with a `file` target creates the review as pending, appends each
     file-level comment via GitHub GraphQL `addPullRequestReviewThread`
     (`pullRequestReviewId`, `path`, `subjectType: FILE`, `body`), checks that
     the pending review's comments match the plan, and then submits the review
     with the approved event and review body (leaving it pending for
     `PENDING`).

When the reviewer asks to save approved comments to GitHub as each finding is
approved, run steps 3 to 5 before the first write. Create the pending review
with the first approved inline comment via the REST review creation endpoint,
record its id and node id, and append later approved comments via GitHub
GraphQL `addPullRequestReviewComment` (`pullRequestReviewId`, `commitOID`,
`path`, `position`, `body`) when REST cannot append. After the last finding,
complete steps 1 to 3 and submit that pending review with the approved event
and review body.

If a GitHub API call fails, stop writing, preserve the approved comment text
locally, and read back from GitHub which review and comments were saved. Tell
the reviewer what was saved and what is missing, then offer to retry the
missing comments, leave the pending review as it is, or delete the pending
review this session created. Submit a pending review only when its comments
match the approved plan.

## Completion

Report the submitted review URL (or pending review id), the GitHub review
event, the count of inline and file-level comments included, whether a review
body was submitted, and the outcome of every finding by slug: posted, skipped,
or withdrawn.

After submitting a review on an open PR (not `PENDING`), arm the harness's pull
request watch tool when available and not declined: watch re-review events and
state changes for non-approval reviews (`COMMENT`, `REQUEST_CHANGES`) to react
quickly to author fixes or questions, and watch only re-review events for
`APPROVE` (with auto-archive on close/timeout when supported).
