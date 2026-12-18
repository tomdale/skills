---
name: review-architecture
description: >
  Zoom out to judge the approach, product and service boundaries, and code
  design of a change or subsystem: whether it lives in the right service, hides
  workarounds for a wrong layer, locks in migration debt, duplicates existing
  primitives, or breaks recent intent. Use when evaluating a PR or local change
  or when code works in parts yet the overall design is fragmented, overbuilt,
  or mismatched with the codebase (not for UI or visual design; use design-ui
  or eradicate-ui-slop).
---

# Review Architecture

Judge whether a change takes the right approach and sits at the right boundary
before judging its lines. For a change review, read the full diff, nearby
callers, recent `git log -n 15 --oneline` on the touched directories,
subsystem `README` or architecture docs, linked specs, and neighboring
services or SDKs in the same domain. Separate the underlying problem from the proposed solution: treat a ticket's
suggested remediation, a draft spec's proposed mechanism, a prior merged PR
cited as precedent or backport, and the author's stated rationale or failure
mode as hypotheses to test against the codebase. Verify both safety claims and
claimed failure modes directly in code, rather than assuming a cited failure can
actually happen or that duplicating a prior mechanism is sound. For an unchanged
subsystem, pin one revision and trace its entry points, modules, and consumers.

## Direction and Boundaries

Evaluate these checks before local code shape, because a wrong boundary
outweighs local polish:

1. **Product and service ownership:** confirm that the endpoint, permission,
   state, or behavior belongs in this service or package. Flag changes that
   leak an internal implementation detail into a customer-facing or
   cross-service contract (for example, checking a customer-team permission for
   an internal runtime detail owned by another team). When one service adds a
   pass-through endpoint or SDK method just to proxy a concern owned by another
   service, ask whether the caller should talk to the owning service directly
   instead of adding another hop and contract.
2. **Mechanism-to-job fit and layer enforceability:** check whether the
   mechanism fits the job without disproportionate operational or maintenance
   cost, and whether the patched layer can enforce the target invariant at all.
   Name the nearest path the layer does not control (abandoned async promises,
   background processes, or sibling callers and tools) when an invariant
   cannot hold at this boundary. Flag operational runtime infrastructure
   (mutable tables, CRUD endpoints, secondary indexes, deletion cascades, or
   event-time reducers) added solely to feed offline analytics or reporting
   with zero runtime readers when append-only events or an existing telemetry
   pipeline fit directly. Also flag growing hand-rolled parsers, lexers, or
   heuristic state machines (especially when forked or accruing iterative
   edge-case patches) where a real parser, structured boundary, or single
   shared owner solves the job cleanly.
3. **Workaround glue:** inspect every added adapter, special-case guard,
   tool- or feature-specific branch inside shared infrastructure, core-type
   widening, permission bridge, or fallback path. Awkward glue often signals
   that the fix lives at the wrong layer or lacks a generic interface; compare
   it against solving the root problem at the canonical boundary, even when
   that diverges from a ticket's or draft spec's suggested remediation.
4. **Premature contracts and migration debt:** check whether the change exposes
   or persists a public API, schema, storage format, or product primitive
   before the underlying model is settled, locking in migration work that an
   existing or managed abstraction avoids.
5. **Existing primitives and cross-repo reuse:** check whether the change
   reimplements a native tool, standard primitive, published SDK, or shared
   backend type discriminator that already exists or should be shared across
   repositories.
6. **Recent-intent alignment:** compare the change against recent commits in
   `git log` on the touched directories. When the diff undoes, bypasses, or
   works around a recent deliberate contract, surface the trade-off explicitly
   so the team decides consciously.
7. **Native artifacts:** for prompts, scripts, configs, and docs, confirm that
   the artifact is written directly for the current system without translated
   or patched-over migration instructions.

## Code Shape

1. **Subtract first:** for each new guard, recheck, wrapper, option, export,
   or shared mutable state field or marker, find the code that already
   enforces the same rule or the production caller that reads it. If a later
   step re-reads the same input before acting, delete the earlier check; if
   nothing imports an export or reads a written state field in production,
   delete the unused symbol or field. Name what the deletion takes with it
   (the symbol, its cache, its tests) and what deleting it costs ("one extra
   read on the enabled path only"). Do not treat tests as proof of a
   production consumer, and confirm whether a shape ever deployed or wrote
   durable or in-flight data before keeping compatibility for it (using
   `cruft` consumer triage when installed).
2. **Fix at the shared boundary:** when a change guards one call site, list the
   other callers of the function or table it guards. If they share the bug,
   move the fix into that shared function or schema default (`createdAt: now`
   repeated at every insert becomes a column default) so every caller gets it
   automatically.
3. **Reject second ways:** check what the standard library, runtime, test
   harness, tracing layer, and sibling modules already provide: a hand-written
   `5m ago` formatter beside `Intl.RelativeTimeFormat`, a raw `fetch` stub
   beside the configured network-mock library, a manual mock reset the test
   runner already performs, or an attribute the tracing layer already records.
   Match the shape of sibling definitions. When a new mechanism covers an older
   one, migrate the old cases and delete the old mechanism while avoiding an
   exception that leaves both in place.
4. **Make invariants structural:** a `typeof x.refresh === "function"` guard on
   a typed member, or casting to a loose record before reading `.stdout`,
   signals the type is wrong or discarded. Ask what discriminated union, schema
   constraint, default, or narrower export holds the rule so callers cannot
   break it.
5. **Trace failures and operators:** trace one real failure through every layer
   the change touches. For example, a proxy that starts validating content type
   turns upstream JSON errors into 502s, and code that throws midway through
   parallel writes leaves partial state unless it validates all inputs before
   writing. For new telemetry, ask how an operator will query it in their
   existing tool without adding a parallel log format. Where a feature covers
   only some inputs, check what users see across the rest and skip the
   uncovered path to avoid mixed results.

When installed, use `abstraction-boundaries` (Focus Questions) for helpers that
repeatedly re-resolve the same ID, and `naming-code` for names that need a
paragraph to explain.

## Output

Report up to 5 architectural findings, ranked by leverage (Direction and
Boundaries first, then Code Shape). Do not decide whether a finding should
block merge; tag each finding with these factual fields so the coordinator can
make the overall call:

- `kind`: `design` or `question`
- `harm`: `security_or_data`, `broken_behavior`, `tech_debt`, or `minor`
- `reach`: `production` (includes code shipping in a public artifact even
  behind a hidden command or flag), `pre_prod`, or `internal_or_test` (judge by
  what ships and who runs it, not by package or repository name)
- `fix_later`: `hard_to_undo`, `costly`, or `easy`
- `proof`: `ran_code`, `verified_in_code`, `uncertain`, or `needs_author`

For each finding, also state:

- `path:line` (or the service and module boundary) and the modules involved;
- what the current approach costs callers, operators, or maintainers (broken
  contracts, wrong service ownership, migration debt, or maintenance trap);
- a concrete replacement boundary, deletion, or simpler shape, the symbols and
  tests it removes, what changing it costs, and any real constraint that could
  justify the current shape.

When several separate problems (such as unused indexes, fragile reducers, lost
history, and expanded deletion blast radius, or repeated edge-case patches and
bugs clustering in the same hand-rolled parser or forked module) share one root
cause in the chosen storage, transport, or parsing design, combine them into
one top-level approach finding. Exclude line-level runtime edge cases (null
handling, concurrency races, off-by-ones, test flakes), which belong to
correctness review, and omit vague discomfort lacking a concrete alternative.
If the approach and design are tight, say so plainly.
