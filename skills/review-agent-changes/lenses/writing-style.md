# Prose and Writing Style

Review prose in READMEs, docs, comments, help text, changelogs, examples,
migration notes, and model-facing descriptions against the `agent-voice`
standard. Run `voicecheck` on changed prose files when available and judge each
flagged sentence against that standard. Prose should state durable facts the
way a maintainer describes a system to someone who needs it, without attention
flags, research scaffolding, or amplifier metaphors.

## Zero-tolerance tells

Flag every occurrence of these patterns in reader-facing prose, even a single
instance:

- **Epistemic tags and field-study framing:** every epistemic tag or callout
  such as `**Inferred:**`, `**Observed:**`, `**Unverified:**`, `**Verified:**`,
  `**Certainty:**`, `**Finding:**`, and `**Evidence:**`, along with prose uses
  of `evidence`, `finding`, `observation`, `observed`, `inferred`, `proved`,
  `certainty`, and `corroborate` that grade or dress up a claim as a field
  study, and self-certifying candor (`honest`, `candid`, `frank`, `transparent`)
  vouching for the author's own prose. Literal uses with ordinary meaning (such
  as "finding a file" or "an honest account of an incident") are fine. State the
  fact directly and give the path, command, or version label (such as "Tested
  on") that supports it.
- **Research narration and draft provenance:** sentences narrating how the
  author inspected files or reached a conclusion ("from reading the code",
  "somewhere in"), plus unrequested status, date, author, or session bylines.
- **Bugs documented as intended behavior:** broken code, dead branches, or
  oversights written up as part of the product contract, or inline bug caveats
  placed in user documentation. Report defects separately and keep
  documentation focused on intended behavior.

## Construction tells

Report these patterns when they repeat or work as formulaic padding. Defer to
the repository's own writing conventions where they exist (some houses use em
dashes as standard punctuation), and treat the patterns below as machine tells
unless local precedent contradicts them.

- **Em-dash overuse** as a catch-all pause and connector where commas, periods,
  or reordering work better.
- **"X remains <adjective>."** An invariant framed as status with no
  consequence, such as "Defined empty strings remain authoritative." State the
  contract the code enforces.
- **"worth naming" / "worth noting" / "it's important to note"** and similar
  openers that announce relevance without supplying content.
- **Paired and balanced constructions** ("not only X but Y", "both X and Y",
  stacked three-part parallel lists) used for symmetry without distinct logic.
- **Habitual sentence-openers** that transition without relating:
  "Notably," "Additionally," "Moreover," "However," "In other words".

## Word-level tells

Report repeated semantic amplifiers that claim structural weight the argument
should earn on its own:

- `seam`, `seamless` — perfect-join claims pasted over composition.
- `load-bearing` — applied to every important point beyond a single structural
  dependency.
- `lanes` — a concern-separation metaphor used where a plain subject identifies
  the component or stage.
- `delve`, `tapestry`, `landscape`, `myriad`, `testament`, `leverage`, `pivot`,
  `foster`, `unlock`, `crucial`, `navigate`, `siloed`, `robust`, `in the same
  vein`.

Test any stylistic tell by deleting the signpost or swapping the amplifier for
the concrete thing it stands for. If the sentence still states the same fact,
cut the scaffolding.
