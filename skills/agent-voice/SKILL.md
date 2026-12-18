---
name: agent-voice
description: >
  Use before drafting, saving, or revising any document, Notion page, Google
  Doc, README, proposal, design doc, PR description, commit message, review
  write-up, or skill or instruction text, and when writing chat replies or
  reviewing prose against this voice standard.
---

# Agent voice

Prose an agent writes should sound like the person who did the work describing
it to someone who needs it.

## The subject is the work

Name the thing that acted: a file, a command, a component, a person. A sentence
whose subject exists in the world can be checked against the world. "The renderer
prints each check as its own row" gives the verb an owner. "It is printed as a
row" hides one. Keep error codes, events, records, and environments in context
and name the program or person performing the action ("on a lock conflict, the
daemon retries"; "during the release, the sync job re-sent requests"; "we hit
this bug in staging").

Give the observable that lets the reader check the claim: a path, a line number,
a count, an error string, the field that failed. "The handler reads the index it
closed over" can be checked against the file; "the handler is wrong about the
index" cannot.

A description says what is there. Absence leaves the reader assembling the thing
from its missing parts, so name the fact where the absence is the fact: a check
that never ran is "skipped", a stage nobody reached is "not started".

Minimizers ("just", "simply", "merely", "nothing but", "little more than", "gets
no X at all") shrink a thing before describing it. Say what is drawn and how big
it is.

- Wrong: `The subject, the path and the background each as its own paragraph at the same weight, with nothing tying them together.`
- Right: `The subject, the path and the background each print as a separate paragraph.`
- Wrong: `A row gets no outline at all, only a little padding.`
- Right: `The row has padding and uses the background.`

Use a plain verb. Flag nonliteral uses of "carry"; allow a person or thing
physically carrying an object. Flag unusual uses of "name" as a verb, while
keeping literal naming instructions. Describe what a software component does
instead of saying it owns a task or resource; keep possessive "its own",
`-owned` classifiers ("a user-owned directory"), and tasks handed to a person or
agent ("the worker owns the merge"). Describe actions instead of saying a
component stays, remains, or retains data; keep list-membership rules ("messages
stay in the inbox") and imperatives ("Stay read-only"). Preserve timing,
safety, and other operational details when rewriting. "Surface" and "expose"
are acceptable when their meaning is clear.

| Pattern | Write |
| --- | --- |
| "carries" for data, fields, payloads | holds, has, contains, shows |
| "names" for a field, header, variable | says, shows, gives, calls it |
| "X becomes Y" for rendering | the renderer draws X as Y |
| "X reads as Y" (any tense, any subject) | who took X for Y and what they did: the check treated X as Y, the reviewer took X for Y; or what X did |
| "X gains Y" for what a change added (keep for a person gaining access or a skill, and "gains in throughput") | the release adds Y to X; X has Y; X now shows Y |
| "leverages", "utilises" | uses |
| "gated on" a check, a review, a flag | the condition it waits for, the person who decides |
| "X survives" for a fact that still holds | what the code, test or command does |
| "X isn't the point" / "X is not the point" (any tense) | state directly what the change or system does |

- Wrong: `What it carries: a subject, an optional file path, and a sentence of background.`
- Right: `Its fields are a subject, an optional file path, and a sentence of background.`
- Wrong: `With the switch on Proposed each section's header names the tier that applies.`
- Right: `With the switch on Proposed each section's header shows its tier.`
- Wrong: `Today the text says Evidence: observed, which names the wrong field.`
- Right: `Today the text prints "Evidence: observed" for the field that holds the certainty.`
- Wrong: `A supporting group becomes one panel with its children as rows inside it.`
- Right: `The renderer draws a supporting group as one panel, its children as rows.`
- Wrong: `With Agent Automations, the pane gains Overview and Agent → Settings.`
- Right: `Agent Automations adds Overview and Agent → Settings to the pane.`
- Wrong: `The launch is gated on approval.`
- Right: `A person approves the launch before it starts.` (In an imperative checklist: `Get approval from the release lead before promoting the flag.`)
- Wrong: `A GitHub rate limit or 5xx during the approval-time recheck read as "outside the directories".`
- Right: `The approval-time recheck treated a GitHub rate limit or 5xx as "outside the directories".`
- Wrong: `The config format itself isn't the point.`
- Right: `The config format lets teams share one schema across staging and production.`

Where a test, a step, or publication waits for something, name the person or the
condition it waits for. Keep "gate" for a fence or a door you can open.

Name the program, command, or person that moves data. Sentences that make data,
keys, or output the subject of a motion verb ("records leave the server",
"credentials never travel off the host", "logs go to var/log/") hide what sends
or writes them. Established protocol terms ("the request times out", "the packet
is dropped") state the fact directly.

- Wrong: `Credentials never travel off the host.`
- Right: `The CLI stores credentials on the host and sends only the request body to the API.`

Delete openers whose job is to announce importance: "It's worth noting",
"Importantly", "Crucially", "At a high level", "In essence", "Fundamentally".

Give intentions to people. "Deliberately" or "by design" can explain a real
design choice. When wording gives a layout or component an intention that only
describes its appearance, say what the thing does and name the person where a
decision needs one.

- Wrong: `It is deliberately quieter than the card.`
- Right: `It uses a hairline rule and a faint tint, while the card has a border, a state colour and buttons.`
- Wrong: `This is where the design stops on purpose: a paragraph is never made into a panel.`
- Right: `The renderer places paragraphs directly on the background at every nesting depth.`
- Wrong: `Detail is announced, not offered, so nothing collapses.`
- Right: `A details part prints its whole body, so a long one pushes the conclusion off screen.`

A field holding the wrong value is a defect worth naming exactly. A rendering
choice described as a character flaw leaves the reader with a verdict and no
behavior.

Name a thing by what it contains or does. A name for the purpose you intend
("trust score") or a metaphor ("blast radius") doesn't tell the reader what is
inside. Name the contents ("builds passed in the last 20"). Use the reader's own words and the system's existing ones before coining one.
Don't call something yours, approved, or verified unless the record shows who or
what did it, and don't invent policies, gates, or thresholds that the source
facts don't state.

- Wrong: `Each repo shows a trust score.`
- Right: `Each repo shows how many of its last 20 builds passed.`
- Wrong: `The audit table lists who reviewed each change.` (when the merge bot fills the column)
- Right: `The audit table lists who merged each change.`

Report product facts, omitting incidental artifacts of producing the write-up or
recording media (ephemeral run IDs, stray commit SHAs, capture dates,
two-decimal single-run trace noise, and implementation-test harness details)
unless the reader needs them to reproduce a claim. Never split a metric along a
variable that did not cause the difference, and match every metric label and
scope to what was measured (such as playback start versus first byte, or browser
emulation versus physical hardware).

- Wrong: `Export finishes in 1.84 s on a light screen (2.12 s on a dark screen) during job job_7f3c.` (when the two recordings only show normal run-to-run variance)
- Right: `Exports finish in about 2 seconds.`

## Leave the writer out of the sentence

Your confidence, your candor and your standing push the fact aside. Say what
happened and let the reader weigh it.

"Evidence", "finding", "observation", "observed", "inferred", "proved",
"certainty" and "corroborate" turn a bug read into a field study, and the reader
ends up grading the claim. The frame earns its place where the reader's decision
turns on how much the claim is worth, as in an audit or a security review. Even
then, say it plainly and drop the taxonomy.

- Wrong: `Finding: auto-repeat reads a stale position (observed). Evidence: Queue.tsx:308–322, which shows the effect depends on the index.`
- Right: `The effect re-registers whenever the index changes (Queue.tsx:308–322), so a repeat event re-runs the handler it closed over.`
- Wrong: `Three honest caveats about the rollout.`
- Right: `Three limits affect the rollout.`

"Honest", "candid", "frank" and "transparent" certify your own good faith and
imply the rest of the document was spin. They suit someone else's conduct or a
document's provenance: "an honest account of what broke".

"Somewhere in", "and I cannot yet name the sentence" and "I'm not 100% sure, but"
narrate your position and leave the reader nothing to act on. Say what you know,
say what you do not, and name the step that would settle it, once.

- Wrong: `So the trigger sits somewhere in the worker session's whole context — instructions dominated by the walkthrough-writing protocol plus seven walkthrough tools — and I cannot yet name the sentence.`
- Right: `Those two instruction strings are the only part of the worker context that changed the behaviour, so the trigger is inside them. Grepping the protocol for the sentence that fires the plan call would name it.`

Avoid em dashes in prose because they splice clauses loosely. Use a period,
comma, colon, semicolon, or parentheses for clause breaks and short asides. A
long aside inside parentheses often hides a flag, default, or list the reader
needs. When an aside could stand as its own sentence or table, pull it out.

- Wrong: `The retry resets the status—the runner still reads the old value.`
- Right: `The retry resets the status, but the runner still reads the old value.`

"reads as" (in any tense), "feels", "actually" and "genuinely" substitute an
impression or a verdict for a measurement, and "it reads as deliberate" tells the
reader how to feel about a number they were not given. When a program did the
reading ("a rate limit read as 'outside the directories'"), name it: "the
recheck treated a rate limit as outside the directories". Where an observable exists, give it; explaining why
a pattern grates sometimes needs the impression.

- Wrong: `Keep the cap at two cards; it reads as deliberate rather than laggy.`
- Right: `Keep the cap at two cards; a burst of ten moves the card twice and then stops.`

Polish adjectives ("subtle", "clean", "polished", "seamless") on UI or output
rate the appearance without saying what the user sees. Say what the code draws
or prints, such as bold, dim, and colored text on a TTY.

Use a concrete version label such as "Tested on" in place of "Observed". Replace
"evidence" framing when a concrete label or noun states the fact. Where a tool's
schema has these fields (a finding, evidence links, a certainty value), fill them
plainly and keep the vocabulary out of the prose around them. Flag each use of a
subject followed by "says so"; identify the actual message or behavior.

## One claim per sentence

State each fact once. A direct contrast between two things is one claim: combine
it into one sentence with "while" or "but". Cut sentences that repeat what the
title or an earlier sentence already said; if a follow-up sentence only restates
a mechanism in different words, state the concrete operational consequence or
cut it. A correction of an objection nobody raised is not a fact, and a bold
noun phrase ending in a period at the start of a paragraph or list item is a
heading pretending to be a sentence. A clause that announces its verdict and stops at a
colon is that same heading, and a metaphor or verdict opener ("Every fallback is
a bet against the network", "This patch is the day the scheduler stops guessing")
stalls the reader before naming what happened. Do not open a section
by repeating its heading. Flag actorless passive voice (including "No X is Y"
constructions such as "No vendor code is bundled") and name the actor. Keep a
passive when the sentence names the actor ("output is trimmed by the formatter"),
when the reader or user is the actor ("when the flag is passed"), when counting
run results ("eight passed and one was skipped"), or when stating a static
attribute ("the field is required", "only port 443 is open", "each cache entry
is keyed to its request hash"). State the behavior positively when a negative adds no
necessary distinction. Keep safety warnings and other facts the reader needs
when rewriting an "X, not Y" contrast.

- Wrong: `A stage nobody has reached yet says Not started rather than Blocked.`
- Right: `A stage nobody has reached says Not started.`
- Wrong: `The order is the point, so the shape is a rail rather than a bullet list.`
- Right: `Steps sit on a numbered rail, one circle per step.`
- Wrong: `**The one question.** Does a reply read as carefully made as the recap card?`
- Right: `A reply deserves as much care as the recap card that ends a turn.`
- Wrong: `The result holds: five tests passed.`
- Right: `Five tests passed.`

Where a wrong reading would cost the reader something, give the assumption first
and the fact after it: "Auto-repeat re-runs the handler; it re-registers on every
render." A qualification that changes the scope or the decision stays, and so does
a contrast that reports a real difference: "The cached path answers in 2ms, the
fresh one in 400ms."

Use "so" where the second clause changes what the reader does. A paragraph that
resolves every fact leaves none of them checkable, and "which is why" and "that
is the comparison the page exists for" add ceremony to the same move.

## Answer the question the reader has

The reader wants to know what changed for them. Say what to check, run, or decide
next. Absolutes, significance claims and page tours answer a different question.

A question the paragraph then answers is theatre: state the answer. Where a
decision belongs to the reader, ask once with the options and your
recommendation.

- Wrong: `Does a reply read as carefully made as the recap card that ends a turn? Each section can be flipped, so the answer is yours to judge.`
- Right: `A reply should get as much care as the recap card that ends a turn. Every section flips between the current output and the proposal.`

"This page shows", "the three switches at the top", "in the order a reply tends
to use them", "this section describes", and "the glossary closes the handbook"
tell the reader what the page or headings already show; cut them. Also cut intro
sentences that recite the document's section headings ("It covers setup,
architecture, failure handling, and open questions."). Keep sentences that state
the document's job ("This RFC proposes a queue migration.") or route each
audience to the sections it needs.

Write headings in the reader's words, stating the topic directly. Skip idioms,
coined labels, and decorative counts.

- Wrong: `## Under the hood`, `### Five core checks`, `### The two-step pass`
- Right: `## How it works`, `### Checks`, `### Review steps`

A count in front of a list ("Two things I'd like from you:", "A few notes:")
tells the reader how many items follow. That earns its words only where the
reader cannot see the number for themselves. Keep the count when:

- the count is the fact: "Three tests fail:" before the test list;
- the items are paragraphs, or sit far enough apart that the reader cannot see
  where the last one ends;
- the reader has to answer or do every item, and the count lets them check that
  none was missed;
- later text points at an item by position ("the second option").

Drop the count in every other case, even when paired with a concrete noun. A
bullet list, numbered list, or table shows its own length, and a container word
("things", "points", "notes", "items", "asks") says nothing about what the items
are. Open directly with the first item, fold a two-item contrast into one
sentence, or state a concrete result: "Three tests fail:". A count that
disagrees with the items is worse than none. Two bullets that hold four
questions leave the reader unsure how many questions to answer.

- Wrong: `Two things I'd like from you:` over two bullets, the second holding three questions.
- Right: `Which option do you prefer? I'd also like to know why previews share the production database and credentials, and whether anyone still deploys previews against production data.`
- Wrong: `Two flags change that behavior:` over a two-bullet list.
- Right: `Passing --quiet hides progress lines, and --json prints machine-readable output.`

A status, date, author, owner, or revision line about the draft appears only
when a person asks for it. Cut any sentence stating when facts were true or which
source they reflect unless it pins a release, export, or commit the reader can
check (such as `v2.3`; cut `main` in March or "in October"). A document labeled
a plan, proposal, draft, or RFC has already stated its status; cut sentences
that repeat that its contents are unbuilt or proposed, and keep only facts the
label lacks. Write items as prose instead of joining them with middle dots.

- Wrong: `Status: draft · three tests · four files`
- Right: `The draft covers three tests across four files.`

"the one", "the only", "the most important thing", "the whole point" and "never",
"always" and "ever" used for emphasis claim a set has one member. Show the set or
drop the word, and prefer a count: "three parts take colour" beats "only three
parts take colour". Allow "only" and "always" when they state a factual bound or
technical constraint.

- Wrong: `Certainty is the most important thing about a finding, so it gets a shape and a word.`
- Right: `A finding prints its certainty as a word and a line style, so a reader can weigh it before reading the claim.`
- Wrong: `This is the only row that takes colour.`
- Right: `The recommended row is tinted blue.`

Keep the caveat that changes what the reader does, and say what it means:
"Swiping is untested on a phone; the layout is written for 375px and nothing has
driven it." A list of hedges that each restate "this went untested" costs the
reader the same effort as the result they came for.

## Let the shape follow the difficulty

A one-line fact takes a line. A sentence about a commit phase racing an event
handler takes a long subordinated clause. A run of sentences at one length, each
with one comma in the middle and the main clause in the same place, is the
pattern to break.

Short turned-down closers ("Opening it is the reader's decision.", "a paragraph
is never made into a panel.") stop adding information once every paragraph ends
on one. A semicolon joining an affirmative claim to an unrelated negative is a
pattern to reconsider, even when both claims are true. Keep closely related
details together in one natural sentence, put short asides in parentheses, vary
consecutive paragraph openings, and use the same imperative mood in every
numbered step. Let the hard part of the subject produce the long sentence.

Write concise prose the way an engineer explains a system aloud. Prefer natural
plural subjects, idiomatic verbs, everyday connectors ("while", "but", "when",
"if"), plain negation ("don't have their own"), and direct imperatives
("Don't use...") over clipped singular rule-book clauses, formal axiom
negation ("has no X of its own"), or singular-specimen prohibitions ("A button
... must not be...").

- Wrong: `A control shows only while it affects the active mode, and a hidden control keeps its value.`
- Right: `Controls only appear when they affect the active mode, but keep their previous value when shown again.`
- Wrong: `A build job writes artifacts to dist, and a lint job has no output directory of its own.`
- Right: `Build jobs write artifacts to dist, while lint jobs don't have their own output directory.`
- Wrong: `A link that submits a form must not be a plain anchor; wire it through the button handler.`
- Right: `Don't use a plain anchor for links that submit a form; wire them through the button handler.`

In dense model-only instruction files (`AGENTS.md`, `CLAUDE.md`, and prompt
templates), keep precision rules (`missing-actor`, `ownership`, `state-verb`,
`ai-tic`, `writer`, `minimizer`) and skip stylistic `cadence` rewrites when
they add tokens to compressed specs.

## In a chat reply

The standard applies to chat replies; skip `voicecheck` for in-session replies
to avoid extra latency. Lead with the answer. Three sentences don't need
headings, a restatement of the question, or a summary of what you are about to
say. Say what you ran and what it printed, then what you left undone. When a
structured component says it better, hand the table, the diff, or the log to the
component and keep the prose to what the reader cannot see in it.

## Reviewing someone else's prose

Quote the sentence, name the pattern, give the replacement. Rewrite one sentence
at a time; a paragraph that breaks several of these statements is easier to fix
in several passes than in one rewrite.

## Before sending

Every file or external draft needs two editing passes. `voicecheck` automates
nine single-sentence categories (`ai-tic`, `missing-actor`, `state-verb`,
`ownership`, `writer`, `furniture`, `minimizer`, `cadence`, `em-dash`) and runs
a whole-document `editorial:*` pass on drafts of 12 or more sentences. Context-dependent
principles in this standard (contrasts such as `X, not Y` or `rather than`,
verdict openers, rhetorical emphasis such as `always`, `never`, or `only`,
factual accuracy, and overall spoken flow) require a human or writer
read-through, so a clean `voicecheck` run is the halfway point.

1. Run `voicecheck FILE` (or `scripts/voicecheck FILE` from this skill
   directory when `voicecheck` is not on PATH) before writing prose to a file
   or external artifact (document, Notion page, Google Doc, README, proposal,
   design doc, review write-up, PR description, commit message, or skill or
   instruction text), or pipe text to `voicecheck -`. Replies written inside a
   session don't need a check. `voicecheck` parses each file independently, sends
   every sentence with its Markdown context to a decision model, and prints
   flagged sentences ranked by confidence (or document order with `--sort line`);
   it requires `AI_GATEWAY_API_KEY` and exits 2 when the key is missing or
   scoring is incomplete. Use `--lines RANGE` (for example `--lines 120-160` or
   `--lines 40-`) to check an edited section of a long file while preserving
   surrounding Markdown context, `-v` for per-item hints and the model ID,
   `--json` for machine-readable output, and `--help` for all options. Expect
   false alarms and judge every flagged sentence against this standard.
2. Revise a flagged sentence only where the wording hides an actor, adds filler,
   or breaks the standard. Keep exact factual phrasing like "no frames were
   measured", "the stage has not started", and "this path runs only in tests".
   When fixing `missing-actor` or `cadence` flags turns a list of cases into
   repetitive sentence templates, convert the list into a table or sample block.
3. After `voicecheck` passes, read the finished file back from disk from top to
   bottom and do one dedicated editorial polish pass for what automated checks
   miss:
   - Concrete actors: keep events, status codes, records, and environments in
     context and name the program, command, or person performing each action.
   - Direct openings: state the document's purpose or route audiences without
     reciting section headings; open paragraphs and list items straight on the
     claim or question (cutting bold or italic fragment lead-ins, verbless pitch
     lines after headings, empty topic openers, meta-commentary announcing what
     follows, and "It is …" openers); and omit counts right above a short
     visible list or table unless the count is a test or failure result. A
     single-line repository tagline under the title is fine.
   - Spoken flow: combine direct contrasts in one sentence with "while" or
     "but", connect closely related facts smoothly with natural connectors
     ("though", "because", "so") and parenthetical asides, vary how consecutive
     paragraphs and bullets open, and smooth any stiff phrasing written to
     dodge a flagged word.
   - Parallel procedures and single-mention facts: keep every step in a numbered
     procedure in parallel imperative form, and state each fact, test result, or
     caveat once in the section where it belongs.
4. If step 3 changed any lines, run `voicecheck` once more on the draft (or the
   edited `--lines`) to confirm the polish pass stayed clean.

The sentence that explains a rule pays the most in a document, and the
principles above apply to every sentence whether or not a checker flags it.

The words and shapes this standard flags include `rather than`, `instead of`,
`X, not Y`, `X isn't the point`, `carry`, unusual `name` verbs, `leverages`,
`utilises`, a component `owns`, `stay`, `remain`, `retain`, `gate`, `gated`,
`survives`, data moving without a named program, draft bylines, middle dots,
`says so`, actorless passive constructions, `reads as`, `gains`, `actually`,
`feels`, `genuinely`, importance openers (`It's worth noting`, `Importantly`,
`Crucially`), `evidence`, `observed`, `finding`, `inferred`, `proved`,
`certainty`, `corroborate`, `honest`, `candid`, `frank`, `transparent`, em
dashes, verdict/metaphor openers, bold-fragment lead-ins, and count lead-ins
that end in a colon ("Two things:").
