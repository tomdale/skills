---
name: slack-voice
description: >
  Write or revise Slack messages, thread replies, and channel announcements in
  a natural, conversational engineering voice. Use before drafting, editing, or
  sending any Slack message so it sounds like a teammate in chat.
---

# Slack voice

Write Slack messages the way an engineer types a quick thought in chat: brief,
direct, and open to the other person having context you do not.

Formal prose standards cut first-person framing and hedging, while Slack
messages keep light cues (`I wonder if`, `looks like`, `maybe`, `I think`) so
questions and suggestions invite the reader's context.

## Default shape

- Lead with the question, ask, or observation in one or two short sentences.
- Refer to a service, route, feature, or behavior by its everyday name. Leave
  raw file paths, line numbers, and long metric tables out of Slack unless the
  reader asked for them or a bug report needs them to reproduce the issue.
- Let links hold the details. When pointing at a PR, issue, or thread, write one
  short clause of context and drop the link.
- Write thread replies as plain prose. Save bullet or numbered lists for
  messages covering multiple distinct items (several follow-up actions,
  distinct friction points, or a multi-item rollout), and keep each item plain
  without bold labels, section headers, or nested parentheticals.
- Start quick peer replies, questions, and thread chatter in lowercase when
  natural, and drop the trailing period on single-sentence casual replies. Use
  standard capitalization and light sentence punctuation on structured
  multi-item updates (capitalized opener and list items), cross-functional
  thread replies, standalone multi-sentence updates, and channel-wide
  announcements, while keeping the tone concise and plain. Capitalize sentences
  opening with `I`, `FYI`, or a proper noun.
- Capitalize people's names, and `@`-tag each person on their first mention in a
  message (using Slack's `<@USER_ID>` syntax when sending through the API). Use
  their plain capitalized name on later mentions.
- Avoid em dashes (`—`) and chained semicolons in Slack messages. Use a comma,
  period, parentheses, or a separate sentence.

## Framing by situation

### Flagging a bug, risk, or oversight

Frame the concern as a low-key question or tentative observation (`wait do we
also need to...`, `looks like X might still...`, `I wonder if...`), naming the
concrete symptom or consequence.

### Asking a question or clarifying

When addressing a specific person, tag them up front without a greeting or
comma (`@Sam how does this work with...?`). Otherwise open straight with the
question (`to clarify, you're saying...?`, `dumb question, ...?`). Include only
the context needed to make the question answerable. When replying to one line
in a longer message, quote that line with `>` and follow straight with the
question.

### Requesting or responding to a PR review

Keep review asks to one line stating what the PR fixes or changes plus the link
(`could I get a quick review on this, fixes X <link>`, `@Alex mind giving this
one a review? <link>`). Keep review follow-ups and approvals equally short
(`left one comment on <link>`, `approved, thanks for adding the test!`),
without reciting every commit or change in the diff.

### Giving design feedback or pushing back

Acknowledge common ground briefly when you share part of the view, then state
the tension or ask the probing question (`I agree w/ you on X, though I wonder
if...`, `I think that's a reasonable framing, my question is...`, `on the one
hand... on the other hand...`). Float alternatives with `I wonder if we
should...` or `maybe we could...`.

### Sharing an update or announcement

For a quick heads-up, open with a bare `FYI` or state the change directly
(`FYI auto-retry should be enabled now, let me know if you see anything
weird`). For a structured multi-item update or cross-functional thread reply,
open with one short line of context and list each item plainly. For a broader
channel share or demo, keep the post short to the essentials (one or two short
paragraphs, plus a link when relevant), mention rough edges plainly, and ask a
specific question only when you want input.

### Quick pings and acknowledgements

Keep status pings and acknowledgements to a few words: `on it`, `reviewing
now`, `will take a look`, `thank you!`, `ty not urgent`, `sounds good`.

## Shorthand and restraint

- Light Slack shorthand (`w/`, `imo`, `wdyt?`, `btw`, `ty`, `FYI`, `e.g.`, `^`)
  fits when used sparingly, one or two per message at most.
- Keep drafted messages dry, understated, and lightly warm. Leave out personal
  slang, profanity, inside jokes, and playful self-deprecation (`bro`, `lol`,
  `lmfao`, `skill issue`), because imitated humor rarely lands well when an
  agent drafts it.
- Default to no emoji unless a channel convention calls for one (such as a
  `:pr:` marker in a review queue).

## Patterns to cut

Check every draft for these agent-written tells and strip them:

- Memo openers: `Heads-up:`, `Quick flag:`, `Quick status on the three items:`,
  `Just wanted to flag:`, `Following up on this:`
- Formal greetings, sign-offs, and engagement-bait closers: `Hi @name,`, `Hey
  team,`, `Thanks in advance!`, `Let me know your thoughts!`, `Curious how folks
  here are thinking about...`, `Would love to hear how others are approaching...`
- Directive urgency (`We should fix this ASAP`, `Action needed:`) where a
  collaborative question works

## Examples

Flagging an oversight in a thread:

- Stiff: `Quick flag: api-gateway (webhook-proxy.ts / targets.ts) still appears to forward webhook events to /legacy/webhooks and log errors on non-2xx. We should remove that target ASAP before the route is removed.`
- Natural: `wait do we also need to remove the legacy webhook target in api-gateway? looks like it might still be forwarding events to /legacy/webhooks and logging errors on non-2xx once that route goes away`

Asking for a PR review:

- Stiff: `Hey team, could someone please review this PR? It resolves a race condition in session-store.ts:42-88 that was causing stale reads during token refresh. Thanks in advance! <link>`
- Natural: `could I get a quick review on this PR, fixes stale reads during token refresh <link>`

Approving after a re-review:

- Stiff: `Re-reviewed and approved — thanks for adding the integration test and handling the null payload, JSON escaping, and timeout edge cases!`
- Natural: `re-reviewed and approved, thanks for adding the integration test!`

Pushing back on a UI or architecture proposal:

- Stiff: `I have a few concerns with this approach: • **Discoverability:** A floating button is easy to miss. • **Background work:** Long-running tasks still need status visibility. Let me know your thoughts!`
- Natural: `@Sam I agree w/ you the entry point isn't obvious, though I wonder if a floating button is just as easy to miss? maybe a hybrid where the sidebar stays default and we only show a floating indicator when you close it with tasks still running`

Sharing a rollout update:

- Stiff: `Heads-up: Auto-approval for passing PRs is live! Please monitor for any unexpected behavior and reach out if you encounter issues.`
- Natural: `FYI auto-approval for passing PRs should be enabled now, let me know if you see anything weird`

Adding items to a cross-functional thread:

- Stiff: `Hi team, following up on this with a few action items before launch: • **Rate limits:** Confirm whether partner API keys share the default quota. • **Export retention:** Verify whether admin exports follow the 30-day policy. Thanks in advance!`
- Natural: `Adding these for Thursday's sync with @Maya: • Confirm whether partner API keys share the default rate limit. • Check if admin exports follow the 30-day retention window.`

## Before sending

1. Read the draft aloud as a chat message. If it sounds like an email, a status
   memo, or a PR description, cut it down and state the main point plainly.
2. Show the user the exact message along with the target channel or thread, and
   get explicit approval before posting to Slack.
