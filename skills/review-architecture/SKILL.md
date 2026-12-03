---
name: review-architecture
description: >
  Zoom out to judge the software architecture and code design of a change or
  subsystem: what to delete, where a fix belongs, what duplicates existing
  machinery, what types should enforce, and how failures play out end to end.
  Use when code works in parts yet the overall design is fragmented,
  overbuilt, or mismatched with the codebase (not for UI or visual design; use
  design-ui or eradicate-ui-slop).
---

# Review Architecture

Judge the shape of a change or subsystem before its lines: what it adds that
the codebase already had, where each fix should live, and what invariants the
type system should hold. For a change review, read the full diff and nearby
callers cold without author rationale. For an unchanged subsystem, pin one
revision and trace its entry points, modules, and consumers.

## What to Check

1. **Subtract first.** For each new guard, recheck, wrapper, option, or export,
   find the code that already enforces the same rule or the caller that needs
   it. If a later step re-reads the same input before acting, the earlier check
   can go; if nothing imports an export, so can the export. Name what the
   deletion takes with it (the symbol, its cache, its tests) and what deleting
   it costs ("one extra read on the enabled path only"). Do not treat tests as
   proof of a production consumer, and confirm whether a shape ever deployed or
   wrote durable or in-flight data before keeping compatibility for it (using
   `cruft` consumer triage when installed).
2. **Fix it where every caller gets it.** When a change guards one call site,
   list the other callers of the function or table it guards. If they share the
   bug, move the fix into that shared function or schema default (`createdAt:
   now` repeated at every insert becomes a column default) so every caller gets
   it automatically.
3. **Reject second ways.** Check what the standard library, runtime, test
   harness, tracing layer, and sibling modules already provide: a hand-written
   `5m ago` formatter beside `Intl.RelativeTimeFormat`, a raw `fetch` stub
   beside the configured network-mock library, a manual mock reset the test
   runner already performs, or an attribute the tracing layer already records.
   Match the shape of sibling definitions. When a new mechanism covers an older
   one, migrate the old cases and delete the old mechanism rather than carving
   out an exception that leaves two.
4. **Make invariants structural.** A `typeof x.refresh === "function"` guard on
   a typed member, or casting to a loose record before reading `.stdout`,
   signals the type is wrong or discarded. Ask what discriminated union, schema
   constraint, default, or narrower export holds the rule so callers cannot
   break it.
5. **Walk the failure and the operator.** Trace one real failure through every
   layer the change touches. For example, a proxy that starts validating
   content type turns upstream JSON errors into 502s, and a throw midway
   through parallel writes leaves partial state unless the code validates all
   inputs before writing. For new telemetry, ask how an operator will query it
   in their existing tool rather than adding a parallel log format. Where a
   feature covers only some inputs, check what users see across the rest and
   prefer skipping the uncovered path over mixed results.

When installed, use `abstraction-boundaries` (Focus Questions) for helpers that
repeatedly re-resolve the same ID, and `naming-code` for names that need a
paragraph to explain.

## Output

Report up to 5 architectural findings, ranked by leverage. For each finding,
state:

- `path:line` and the modules involved;
- what it costs a maintainer or caller;
- a concrete replacement shape, the symbols and tests it deletes, and what that
  deletion costs.

Omit line-level nits and vague discomfort lacking a simpler concrete
alternative. If the design is already tight, say so plainly.
