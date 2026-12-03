---
name: review-security
description: >
  Audit authentication, authorization, tenancy, untrusted input, webhooks,
  secrets, and trust boundaries using an entry-point table and exploitability
  proof. Use for targeted security reviews or as a specialist pass; use
  review-pr for a general PR verdict and deep-audit for exhaustive multi-model
  sign-off.
---

# Review Security

Audit trust boundaries from an explicit entry-point inventory rather than
reading a diff top to bottom. Pin base and head commit SHAs, keep live working
trees and external systems untouched, and run any local proof-of-concept or
regression test in your own disposable worktree inside an isolated sandbox
without host credentials, shared services, or unrestricted network (otherwise
prove findings statically and disclose the blocker).

## 1. Build the Trust-Boundary Table

List every entry point added or modified by the change **and** every unchanged
entry point whose effective trust boundary shifts through modified middleware,
auth helpers, or shared sinks (grouping equivalent routes):

| Entry point (`path:line`) | Caller and trust level | Authn / Authz check | Tenant / owner scope | Sinks and side effects |
| --- | --- | --- | --- | --- |

Flag any entry point whose authentication, authorization, or tenant check is
weaker than its documented trust model or inconsistent with sibling endpoints.

## 2. Trace Untrusted Input to Every Sink

Follow attacker-controlled input (including headers, payloads, URLs, filenames,
webhooks, external metadata, and LLM or tool output) to every sink, focusing on
the invariants reviewers commonly miss:

- Scope every lookup and mutation by authenticated principal and tenant, never
  a caller-supplied ID alone.
- Validate the exact parsed host and resolved IP the HTTP client connects to
  (denying private, link-local, and metadata ranges for attacker-controlled
  URLs unless specific destinations are explicitly allowlisted and authorized),
  re-check across redirects and DNS resolution, and flag one library validating
  while another fetches.
- Compute HMAC or shared-secret webhook digests over raw request bytes before
  JSON parsing (and use vetted verifiers with pinned algorithms for asymmetric
  or signed-token schemes).
- Missing secrets, missing config, parse failures, and verification errors fail
  closed; keep secrets out of logs, errors, URLs, caches, and client bundles.

## 3. Prove Exploitability

Trace a concrete attacker sequence end to end through live callers and
middleware for every candidate `High` or `Medium` finding, verifying with a
minimal defensive regression test or PoC inside an isolated sandbox when
feasible. Keep confirmed vulnerabilities separate from defense-in-depth
hardening notes.

## Output

Report pinned SHAs, the trust-boundary table, confirmed vulnerabilities
(`path:line`, precondition, attack or proof path, `executed` or `static`,
impact, minimal fix), separate optional hardening notes, and unverified
surfaces with blockers.
