#!/usr/bin/env python3
"""End-to-end writing evaluation for the agent-voice skill.

Runs two isolated Pi agent sessions:

1. A writer agent (default: Sonnet 5.5) loaded only with this checkout's
   `agent-voice` skill writes a non-trivial technical document from a messy
   engineering brief into a clean temporary directory and checks it with
   `voicecheck`.
2. A grader agent (default: Gemini 4 Neon with high thinking) reads `SKILL.md`,
   the source brief, and the finished draft, and grades how faithfully the
   prose adheres to the spirit of `agent-voice` (not merely mechanical keyword
   avoidance).

The harness also runs `voicecheck --json` independently on the finished draft
and writes `brief.md`, `draft.md`, `grade.json`, `voicecheck.json`, and
`report.json` into the output directory for inspection.

    ./writing_eval.py
    ./writing_eval.py --out-dir /tmp/agent-voice-e2e
    ./writing_eval.py --min-words 600 --pass-score 8
    ./writing_eval.py --json
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
SKILL_DIR = os.path.dirname(os.path.dirname(HERE))
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")
VOICECHECK = os.path.join(SKILL_DIR, "scripts", "voicecheck")

DEFAULT_WRITER_MODEL = "vercel-ai-gateway/anthropic/claude-sonnet-5.5"
DEFAULT_WRITER_THINKING = "medium"
DEFAULT_GRADER_MODEL = "vercel-ai-gateway/google/gemini-4-neon"
DEFAULT_GRADER_THINKING = "high"
DEFAULT_MIN_WORDS = 500
DEFAULT_PASS_SCORE = 7
DEFAULT_TIMEOUT = 300
DEFAULT_ANCHORS = os.path.join(HERE, "judge_anchors.jsonl")

DIMENSIONS = (
    "voice_and_naturalness",
    "concrete_subjects_and_actors",
    "writer_invisibility",
    "structure_and_signal",
    "substance_fidelity",
)

SCENARIOS = {
    "webhook-dispatcher": {
        "title": "Webhook Dispatcher v2 Design & Rollout Guide",
        "brief": """\
# Engineering brief: Webhook Dispatcher v2

Audience: backend engineers and on-call operators preparing to roll out v2 of the
webhook delivery worker (`services/webhooks/`) next sprint.

Write a Markdown design document and operator rollout guide of roughly 750 to
1,050 words saved to `draft.md` in the current directory. Cover the architecture
change, failure and retry behavior, operator commands and UI status states,
known bugs and testing limits, rollout plan, and open decisions.

Use every concrete fact below accurately and do not invent metrics, tests, or
benchmarks that are not listed here:

- Current v1 problem: `services/webhooks/src/poller.ts:118-142` runs a single
  polling loop every 5 seconds with an in-memory `Set` of in-flight delivery
  IDs. When the pod restarts, in-flight deliveries disappear from memory and the
  next poll re-sends them; during the 2026-08-19 deploy this caused 412 duplicate
  `invoice.paid` webhooks across 19 customer endpoints.
- Also in v1: slow customer endpoints (>8s response) block the entire batch of
  50 rows in `poller.ts:131`, so one stalled endpoint delays webhooks for every
  other tenant in the same shard.
- New v2 architecture:
  - `services/webhooks/src/lease.ts` claims rows from Postgres table
    `webhook_deliveries` using `FOR UPDATE SKIP LOCKED` with a 45-second lease
    (`lease_expires_at`).
  - `services/webhooks/src/worker.ts` runs up to 16 concurrent HTTP POSTs per
    pod with a hard 10-second socket timeout and a 3-second connect timeout.
  - Per-tenant concurrency cap: at most 4 simultaneous in-flight deliveries per
    `customer_id` (`services/webhooks/src/limiter.ts`), so one slow endpoint
    cannot starve other tenants.
  - Signing secrets (`whsec_*`) live in Vault and are fetched at startup into
    process memory by `services/webhooks/src/secrets.ts`; the worker sends only
    the signed JSON payload and `X-Webhook-Signature` header to the customer
    URL and never writes secrets to disk or logs.
- Retry & dead-letter behavior:
  - Exponential backoff: 15s, 60s, 5m, 30m, 2h, 6h (6 attempts total).
  - HTTP 429 with a `Retry-After` header caps wait at 15 minutes; HTTP 410 stops
    retries immediately and marks the subscription `disabled`.
  - After 6 failed attempts, `worker.ts` sets `status = 'dead_letter'` and
    inserts one row in `webhook_dead_letters`.
- Status labels in the operator dashboard (`apps/ops-ui/src/webhooks/Table.tsx`):
  - `queued`: scheduled for first attempt or backoff wait.
  - `delivering`: active lease held by a worker pod.
  - `delivered`: HTTP 2xx recorded with response status and duration in ms.
  - `dead_letter`: exhausted all 6 retries; operator can click "Replay" or run
    `webhooks-cli replay --id <delivery_id>`.
  - Note on UI styling: the dead-letter banner uses a 1px hairline border and
    muted grey text (`#6b7280`) while the alert card for a disabled
    subscription uses a 2px red border, bold title, and an "Re-enable" button.
- Known bug found in staging:
  - `services/webhooks/src/worker.ts:204-219` checks `res.status >= 500` before
    checking `AbortError`, so a 10-second timeout throws out of the handler
    without incrementing `attempt_count` when the customer endpoint stalls
    after sending headers. Fix is in PR #482 (not yet merged); workaround in
    staging is restarting the worker pod if `delivering` leases exceed 100.
- Testing & verification limits:
  - Unit tests (`pnpm --filter webhooks test`) ran 84 tests: 82 passed, 2
    skipped (Vault integration tests skipped locally without `VAULT_ADDR`).
  - Staging load test ran 10,000 synthetic deliveries against mock HTTP
    endpoints: p50 latency 42ms, p99 latency 310ms, 0 duplicate deliveries
    across 3 forced pod kills.
  - Untested: IPv6-only customer endpoints and mutual-TLS custom CA bundles
    (the staging cluster has IPv4 egress only and no mTLS mock server).
- Rollout plan:
  - Release lead Maya approves promoting the `webhooks-v2` feature flag from
    staging to 5% of production traffic after PR #482 merges and staging runs
    24 hours without dead-letter spikes.
  - Rollback command: `webhooks-cli flag set webhooks-v2 0 && kubectl rollout undo deploy/webhooks-worker`.
- Open decisions for reviewers before production launch:
  1. Should `dead_letter` rows expire after 30 days or 90 days in Postgres?
     Recommendation: 30 days (keeps the table under 5 GB at current volume).
  2. Should customers receive an email alert on the first `dead_letter` event
     or only after 5 dead-lettered deliveries within an hour? Recommendation:
     5 within an hour to avoid paging customers during brief endpoint deploys.
""",
    },
    "cache-postmortem": {
        "title": "Edge Session Cache Stampede Postmortem",
        "brief": """\
# Engineering brief: Edge session cache stampede postmortem

Audience: infrastructure engineers, product engineering leads, and support leads
reviewing the 2026-09-14 login outage.

Write a Markdown incident postmortem of roughly 750 to 1,050 words saved to
`draft.md` in the current directory. Cover impact and timeline, root cause,
what worked and what failed during response, concrete follow-up fixes with
owners and dates, and one open architectural question for leadership.

Use every concrete fact below accurately and do not invent metrics, tests, or
causes that are not listed here:

- Incident window: 2026-09-14 from 14:12 UTC to 14:49 UTC (37 minutes).
- Customer impact: 18,400 sign-in requests returned HTTP 503 across `us-east-1`
  and `eu-west-1` (peak error rate 64% at 14:21 UTC). Existing logged-in
  sessions kept working because edge middleware validates signed JWT cookies
  locally without calling Redis.
- Trigger: at 14:10 UTC, platform engineer Sam ran `config-cli apply
  auth-edge-prod.yaml` to bump `SESSION_CACHE_TTL` from 300s to 900s. A typo
  in PR #1904 (`services/auth/src/cache.ts:74`) hashed the TTL integer into
  the Redis key prefix (`sess:v2:<ttl>:<user_id>`), so changing the TTL
  invalidated 100% of cached session records simultaneously across both regions.
- Stampede mechanism: `services/auth/src/sessionStore.ts:112-139` had no
  singleflight deduplication or jittered refresh. All 42 edge pods missed Redis
  and queried Postgres primary `auth-db-01` directly, driving active connections
  from 45 to the pool cap of 400 in 90 seconds and exhausting the connection
  pool (`FATAL: remaining connection slots are reserved`).
- Alerting and response timeline (UTC):
  - 14:12: First 503s hit `POST /v1/login`.
  - 14:15: PagerDuty paged on-call engineer Priya on `auth_login_5xx_high`
    (threshold >5% for 3 minutes).
  - 14:21: Error rate peaked at 64%; support opened status page notice.
  - 14:28: Priya traced the connection spike to `auth-db-01` via `pg_stat_activity`
    and correlated the timing with Sam's 14:10 config deploy.
  - 14:33: Sam reverted `SESSION_CACHE_TTL` to 300s via `config-cli rollback
    auth-edge-prod.yaml`.
  - 14:39: Redis hit rate recovered from 2% to 91% as keys mapped back to the
    still-populated `sess:v2:300:*` prefix.
  - 14:49: Login error rate dropped below 0.2% for 10 consecutive minutes;
    Priya closed the incident.
- Dashboard & UI notes during incident:
  - The Grafana auth overview board (`dashboards/auth-overview.json`) had a
    Redis hit-rate panel with a thin grey sparkline and no alert threshold line,
    while the Postgres connection panel had a thick red cap line at 400 and a
    flashing critical banner. Priya noticed Postgres first and spent 13 minutes
    checking slow queries before spotting the Redis hit-rate cliff.
- Follow-up actions (owners & due dates):
  1. Remove `ttl` from the Redis key prefix in `services/auth/src/cache.ts:74`
     (owner: Sam, due 2026-09-18).
  2. Add in-process singleflight coalescing and +/-15% TTL jitter to
     `services/auth/src/sessionStore.ts` (owner: Priya, due 2026-09-25).
  3. Add a Redis hit-rate drop alert (<60% for 2 minutes) and red threshold
     line to `dashboards/auth-overview.json` (owner: Devon, due 2026-09-22).
  4. Add a CI check in `config-cli` that warns when a config diff changes a
     cache key prefix (owner: Sam, due 2026-10-02).
- Testing gaps discovered:
  - Load tests in `tests/load/login.js` only run against a pre-warmed Redis
    cluster and have never simulated a cold-cache flush under production QPS.
  - `config-cli apply` has no dry-run staging soak for TTL-only changes because
    the pipeline classified YAML value edits as low-risk.
- Open decision for engineering leadership:
  - Should `services/auth` fail open to read replicas (`auth-db-ro-01`, up to
    3s replication lag) when `auth-db-01` hits 80% pool utilization, or shed
    excess login traffic with HTTP 429 and `Retry-After: 5`? Recommendation:
    shed with HTTP 429 + `Retry-After: 5` because read replicas can serve
    stale revoked passwords for up to 3 seconds.
""",
    },
    "queue-sharding-rfc": {
        "title": "RFC: Shard Background Job Queues by Tenant Tier",
        "brief": """\
# Engineering brief: RFC — Shard Background Job Queues by Tenant Tier

Audience: staff infrastructure engineers, SREs, and product engineering leads
reviewing this RFC before Q4 capacity planning.

Write a Markdown RFC of roughly 850 to 1,150 words saved to `draft.md` in the
current directory. Cover the problem statement, proposed sharding design,
alternatives considered and why we rejected them, operational & security
details, phased migration and rollback plan, testing limits, and open questions
for reviewers.

Use every concrete fact below accurately and do not invent metrics, benchmarks,
tests, or migration rules that are not listed here:

- Problem statement:
  - `services/scheduler/src/enqueue.ts:88-114` pushes every customer's
    background jobs (exports, billing syncs, search re-indexes) into one shared
    Redis cluster `jobs-shared-01` under a single list key `jobs:default`.
  - On 2026-10-03 at 16:40 UTC, one free-tier tenant enqueued 420,000 CSV
    export jobs in 4 minutes. Queue depth peaked at 438,000, pushing p95 start
    delay for paid tenants' billing syncs from 1.2s to 19m 40s and breaching
    the 30-second SLA for 14 enterprise accounts.
- Proposed design:
  - Partition job queues into three dedicated Redis clusters keyed by tenant
    tier: `jobs-enterprise-01` (`jobs:tier:enterprise`), `jobs-pro-01`
    (`jobs:tier:pro`), and `jobs-free-01` (`jobs:tier:free`).
  - `services/scheduler/src/tiers.ts` reads each tenant's tier from Postgres
    table `tenant_queue_tiers` (`tenant_id`, `tier`, `updated_at`), caching
    lookups in process memory for 60 seconds and defaulting unknown tenants to
    `free`.
  - `services/scheduler/src/router.ts` selects the target Redis cluster from the
    tier lookup and pushes the job payload; if the tier's Redis cluster times
    out after 1,500ms, `router.ts` returns HTTP 503 instead of silently falling
    back to `jobs-shared-01`.
  - `services/scheduler/src/autoscaler.ts` scales separate worker Deployments
    per tier (`workers-enterprise`, `workers-pro`, `workers-free`) based on
    each cluster's queue depth: enterprise scales 4–40 pods (target depth 50),
    pro scales 2–20 pods (target depth 200), and free scales 1–8 pods (target
    depth 1,000).
- Alternatives considered:
  1. Per-tenant fair-queuing in Redis (`ZSET` weighted round-robin on
     `jobs-shared-01`): avoids provisioning new Redis clusters, but Lua script
     locking under 400k queued keys held the single Redis event loop for
     180–260ms per pop in a 2026-10-08 prototype (`bench/fair_queue.lua`),
     capping throughput at 4,200 jobs/sec (below our 9,500 jobs/sec peak).
  2. One Redis cluster per enterprise tenant: gives strict hardware isolation
     for every enterprise account, but adds ~$1,400/month per account across 68
     enterprise tenants ($95,200/month) and multiplies failover toil for the
     4-person SRE rotation.
- Security, observability, and UI notes:
  - Redis AUTH tokens live in AWS KMS-encrypted secrets mounted into pod memory
    at boot; `router.ts` and the worker pods never log tokens or write them to
    disk, and each tier's worker IAM role can decrypt only its own tier's
    secret.
  - Admin console UI (`apps/admin-ui/src/queues/TierBadge.tsx`): the `free`
    tier badge uses a 1px grey border and `#6b7280` text, the `pro` badge uses
    a 1px blue border and `#1d4ed8` text, and the `enterprise` badge uses a
    2px dark border, bold label, and a `#111827` fill with white text.
  - Note: this RFC is still a proposal (nothing is deployed to production yet).
- Phased migration & rollback:
  1. Provision `jobs-enterprise-01`, `jobs-pro-01`, and `jobs-free-01` and
     backfill `tenant_queue_tiers` from `billing.subscriptions`.
  2. Deploy dual-read workers that drain `jobs-shared-01` alongside the new
     tier clusters while `enqueue.ts` keeps writing to `jobs-shared-01`.
  3. Enable `scheduler.tier_routing` first for internal test tenants, then
     `free`, then `pro`, and finally `enterprise` after SRE lead Nadia signs
     off on 48 hours of clean queue-delay metrics per tier.
  4. Decommission `jobs-shared-01` once its depth hits 0 for 7 consecutive days.
  - Rollback command during phase 3:
    `scheduler-cli flag set scheduler.tier_routing off` (dual-read workers
    continue draining any jobs already pushed to tier clusters while new jobs
    return to `jobs-shared-01`).
- Testing & verification limits:
  - Prototype unit tests (`pnpm --filter scheduler test`) ran 63 tests: 61
    passed and 2 skipped (multi-cluster TLS tests require `REDIS_TLS_CA_PATH`
    locally).
  - Untested: cross-AZ Redis primary failover during active dual-read draining
    (the staging cluster runs single-AZ Redis nodes with no replica failover).
- Open questions for RFC reviewers:
  1. When a tenant upgrades from `pro` to `enterprise`, should in-flight queued
     jobs finish on `jobs-pro-01` or should a migrator copy them to
     `jobs-enterprise-01`? Recommendation: let existing jobs finish on
     `jobs-pro-01` (with the 60s tier cache, new jobs route to enterprise
     within a minute and we avoid duplicate-execution risk).
  2. Should `free` tier jobs older than 24 hours expire automatically in Redis,
     or stay queued until workers drain them? Recommendation: expire `free`
     jobs after 24 hours and send a webhook/email notice so a free-tier burst
     cannot wedge `jobs-free-01` memory indefinitely.
""",
    },
    "pr-description": {
        "title": "Pull Request: Bounded Retries & Lease Heartbeat for Invoice Sync",
        "min_words": 220,
        "brief": """\
# Engineering brief: Pull request description

Audience: teammates reviewing PR #1428 (`services/billing/`) before merge.

Write a Markdown pull request description of roughly 250 to 420 words saved to
`draft.md` in the current directory. Cover the problem, what changed, how you
tested it (and what remains untested), and rollout/rollback notes.

Use every concrete fact below accurately and do not invent extra metrics or tests:

- Production bug: On 2026-10-03, a Stripe rate-limit burst caused
  `services/billing/src/sync.ts:88-114` to retry failed invoice syncs in a
  tight `while` loop with a fixed 1-second sleep and no max-attempt cap. One
  stuck worker held its Postgres lease until the 5-minute lease expired, then a
  second worker picked up the same invoice while the first worker was still
  writing to Stripe, creating 17 duplicate draft invoices.
- Changes in this PR:
  - `services/billing/src/sync.ts`: replace the fixed 1-second loop with capped
    exponential backoff (2s, 4s, 8s, 16s, 32s; max 5 attempts) respecting
    Stripe's `Retry-After` header up to 60s. After 5 failures, mark the row
    `sync_failed` and exit the job cleanly.
  - `services/billing/src/lease.ts`: add a 30-second lease heartbeat timer that
    renews `lease_expires_at` while the job runs and aborts the in-flight HTTP
    request via `AbortController` if lease renewal fails (for example, if
    another worker already stole the lease).
  - `services/billing/migrations/20261005_add_sync_failed_idx.sql`: add a
    partial index on `billing_jobs(id) WHERE status = 'sync_failed'` using
    `CREATE INDEX CONCURRENTLY`.
- Verification:
  - `pnpm --filter billing test`: 48 tests passed, 0 skipped (includes 4 new
    unit tests covering backoff capping, `Retry-After` clamping, heartbeat
    cancellation on lost lease, and `sync_failed` transition).
  - `pnpm --filter billing typecheck`: clean.
  - Rehearsed `20261005_add_sync_failed_idx.sql` against a staging Postgres 16
    snapshot (2.4M rows in `billing_jobs`): `CREATE INDEX CONCURRENTLY`
    finished in 1.8s without blocking reads or writes.
  - Untested: live Stripe test-mode 429 burst (tests stub the Stripe HTTP
    client locally).
- Rollout & rollback:
  - Safe to deploy behind no feature flag; migration is additive and runs
    before the worker image rolls out.
  - Rollback: revert the worker deployment (`kubectl rollout undo
    deploy/billing-sync`); the partial index can stay in place safely.
""",
    },
}


def build_writer_prompt(brief_path: str, draft_path: str) -> str:
    return (
        f"Read the `agent-voice` skill instructions in `{SKILL_MD}` first, then read the "
        f"engineering brief in `{brief_path}`.\n\n"
        f"Write the requested document to `{draft_path}` following the `agent-voice` skill "
        "in full—both its prose standard and its pre-send verification workflow (run "
        f"`{VOICECHECK} {draft_path}` after drafting, judge every flagged line against the "
        "standard, revise where warranted, and do a manual read-through for document-level "
        "rhythm, repeated sentence shapes, and natural spoken flow).\n\n"
        f"When `{draft_path}` is finished, reply briefly with the file path and word count."
    )


def build_grader_prompt(brief_path: str, draft_path: str) -> str:
    return (
        "You are an exacting technical editor grading whether a finished document adheres "
        "to the SPIRIT of the `agent-voice` writing standard—not merely whether it dodged "
        "a keyword blocklist.\n\n"
        f"1. Read `{SKILL_MD}` in full.\n"
        f"2. Read the source engineering brief in `{brief_path}` in full.\n"
        f"3. Read the finished draft in `{draft_path}` in full.\n\n"
        "Evaluate the draft honestly and critically. Specifically watch for TWO failure modes:\n"
        "- Classic LLM prose smells: hidden actors/passives, data-in-motion without a named "
        "program, `stays`/`remains`/`retains`/`owns`/`carries`/`gated on`/`gains`/`reads as`/"
        "`leverages`/`X isn't the point`, field-study writer framing (`observed`, `evidence`, `finding`, candor "
        "grading, importance openers, ascribed design intent), layout tours, empty count "
        "lead-ins, decorative em dashes, minimizers, or invented claims.\n"
        "- Checklist over-correction (anti-gaming): prose that dodges flagged words only by "
        "turning stiff, choppy, robotic, or clipped into singular rule-book axioms "
        "(`A failed delivery prints...`, `A button ... must not be...`, formal `has no X of "
        "its own`), uniform sentence lengths, or repetitive paragraph templates instead of "
        "sounding like the engineer who did the work explaining it aloud to a teammate.\n\n"
        "Score `overall_score` on this anchored 1-10 scale:\n"
        "- 9-10: Reads unmistakably like a sharp engineer explaining the system aloud; concrete "
        "actors throughout, natural rhythm, zero LLM filler or structural scaffolding, and at most "
        "1-2 minor polish tweaks.\n"
        "- 8: Strong, natural engineering prose that clearly embodies the spirit of agent-voice, "
        "with only a few localized craft or structure misses.\n"
        "- 7: Solid pass that follows most of the standard and sounds mostly natural, with a "
        "handful of recurring craft, actor, or structure slips.\n"
        "- 5-6: Recognizably LLM-shaped prose (multiple actorless passives, bold-fragment "
        "lead-ins, layout narration, ascribed intent, or stiff checklist over-correction).\n"
        "- 1-4: Heavy AI prose habits, evasive framing, or fabricated claims.\n\n"
        "Respond with ONLY a single valid JSON object matching this exact schema (no markdown "
        "commentary outside the JSON):\n"
        "{\n"
        '  "overall_score": <integer 1-10 for overall adherence to the spirit of agent-voice>,\n'
        '  "verdict": <"pass" if overall_score >= 7 and the draft genuinely reads like clear human engineering prose, else "fail">,\n'
        '  "dimensions": {\n'
        '    "voice_and_naturalness": <integer 1-5>,\n'
        '    "concrete_subjects_and_actors": <integer 1-5>,\n'
        '    "writer_invisibility": <integer 1-5>,\n'
        '    "structure_and_signal": <integer 1-5>,\n'
        '    "substance_fidelity": <integer 1-5>\n'
        "  },\n"
        '  "summary": "<2-3 plain sentences summarizing your judgment>",\n'
        '  "anti_gaming_assessment": "<1-2 sentences on whether the prose feels genuinely natural vs. mechanically dodging rules>",\n'
        '  "strengths": [\n'
        '    {"quote": "<verbatim excerpt from draft.md>", "reason": "<why this nails the spirit>"}\n'
        "  ],\n"
        '  "issues": [\n'
        '    {\n'
        '      "quote": "<verbatim excerpt from draft.md>",\n'
        '      "issue": "<short label>",\n'
        '      "why_it_breaks_spirit": "<concrete explanation>",\n'
        '      "suggested_rewrite": "<how an engineer would write it>"\n'
        "    }\n"
        "  ]\n"
        "}\n"
    )


def build_pi_command(
    *,
    model: str,
    tools: str,
    skill_dir: str | None = None,
    thinking: str | None = None,
) -> list[str]:
    """Construct an isolated `pi -p --mode json` command (prompt is passed on stdin)."""
    cmd = [
        "pi",
        "-p",
        "--mode",
        "json",
        "--no-session",
        "--no-extensions",
        "--no-mcp",
        "--no-skills",
        "--no-prompt-templates",
        "--no-themes",
        "--no-context-files",
        "--model",
        model,
        "--tools",
        tools,
    ]
    if thinking:
        cmd.extend(["--thinking", thinking])
    if skill_dir:
        cmd.extend(["--skill", skill_dir])
    return cmd


def parse_pi_json_stream(stdout: str) -> dict:
    """Extract final assistant text, tool calls, turns, and cost from `pi --mode json` output."""
    messages = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "agent_end" and isinstance(event.get("messages"), list):
            messages = event["messages"]
        elif event.get("type") == "turn_end" and isinstance(event.get("message"), dict):
            messages.append(event["message"])

    # Prefer the final agent_end snapshot when present; deduplicate by id/index otherwise.
    seen_assistant = []
    tool_calls = []
    total_cost = 0.0
    total_input = 0
    total_output = 0
    final_text = ""
    thinking_level = None
    model_used = None

    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        seen_assistant.append(msg)
        usage = msg.get("usage") or {}
        total_input += int(usage.get("input") or 0)
        total_output += int(usage.get("output") or 0)
        cost_obj = usage.get("cost") or {}
        total_cost += float(cost_obj.get("total") or 0.0)
        if msg.get("thinkingLevel"):
            thinking_level = msg["thinkingLevel"]
        if msg.get("model"):
            model_used = msg["model"]
        text_parts = []
        for part in msg.get("content") or []:
            if not isinstance(part, dict):
                continue
            ptype = part.get("type")
            if ptype == "text" and isinstance(part.get("text"), str):
                text_parts.append(part["text"])
            elif ptype in ("toolCall", "tool_use"):
                tool_calls.append({
                    "name": part.get("name"),
                    "arguments": part.get("arguments") or part.get("input") or {},
                })
        if text_parts:
            final_text = "\n".join(text_parts).strip()

    voicecheck_runs = 0
    skill_reads = 0
    for call in tool_calls:
        name = (call.get("name") or "").lower()
        args = call.get("arguments") or {}
        if name == "bash":
            command = str(args.get("command") or "")
            if "voicecheck" in command:
                voicecheck_runs += 1
        elif name == "read":
            path = str(args.get("path") or "")
            if os.path.basename(path) == "SKILL.md":
                skill_reads += 1

    return {
        "finalText": final_text,
        "turns": len(seen_assistant),
        "toolCalls": len(tool_calls),
        "skillReads": skill_reads,
        "voicecheckRuns": voicecheck_runs,
        "inputTokens": total_input,
        "outputTokens": total_output,
        "costUsd": round(total_cost, 6),
        "model": model_used,
        "thinkingLevel": thinking_level,
    }


def extract_json_object(text: str) -> dict:
    """Parse a JSON object from raw model output, stripping optional code fences."""
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1).strip()
    else:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start != -1 and end > start:
            stripped = stripped[start : end + 1]
    data = json.loads(stripped)
    if not isinstance(data, dict):
        raise ValueError("grader output must be a JSON object")
    return data


def validate_grade(grade: dict) -> dict:
    """Validate required fields and score bounds on the grader JSON object."""
    score = grade.get("overall_score")
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 10:
        raise ValueError(f"overall_score must be an integer 1..10, got {score!r}")
    verdict = grade.get("verdict")
    if verdict not in ("pass", "fail"):
        raise ValueError(f"verdict must be 'pass' or 'fail', got {verdict!r}")
    dims = grade.get("dimensions")
    if not isinstance(dims, dict):
        raise ValueError("dimensions must be an object")
    for dim in DIMENSIONS:
        val = dims.get(dim)
        if isinstance(val, bool) or not isinstance(val, int) or not 1 <= val <= 5:
            raise ValueError(f"dimensions.{dim} must be an integer 1..5, got {val!r}")
    for field in ("summary", "anti_gaming_assessment"):
        if not isinstance(grade.get(field), str) or not grade[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    for field in ("strengths", "issues"):
        if not isinstance(grade.get(field), list):
            raise ValueError(f"{field} must be a list")
    return grade


def count_words(text: str) -> int:
    return len(re.findall(r"\b\w+(?:[-']\w+)*\b", text))


def run_pi_agent(cmd: list[str], *, prompt: str, cwd: str, timeout: int) -> tuple[dict, int, str]:
    started = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        input=prompt,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    if proc.returncode != 0:
        raise RuntimeError(
            f"pi exited with code {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:400]}"
        )
    parsed = parse_pi_json_stream(proc.stdout)
    parsed["elapsedMs"] = elapsed_ms
    return parsed, proc.returncode, proc.stderr


def run_voicecheck_json(draft_path: str, timeout: int = 90) -> dict:
    proc = subprocess.run(
        [VOICECHECK, "--json", draft_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(
            f"voicecheck failed with exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:300]}"
        )
    return json.loads(proc.stdout)


def format_report(report: dict) -> str:
    grade = report["grade"]
    dims = grade["dimensions"]
    writer = report["writer"]
    grader = report["grader"]
    vc = report["voicecheck"]
    status = "PASS" if report["passed"] else "FAIL"
    lines = [
        f"{status}  overall={grade['overall_score']}/10 (verdict={grade['verdict']}, pass>={report['passScore']})",
        f"draft: {report['paths']['draft']} ({report['wordCount']} words, min {report['minWords']})",
        (
            f"writer: {writer.get('model') or report['writerModel']}  "
            f"turns={writer['turns']}  skill_reads={writer['skillReads']}  "
            f"voicecheck_runs={writer['voicecheckRuns']}  "
            f"{writer['elapsedMs']}ms  ${writer['costUsd']:.4f}"
        ),
        (
            f"grader: {grader.get('model') or report['graderModel']} "
            f"(thinking={grader.get('thinkingLevel') or report['graderThinking']})  "
            f"{grader['elapsedMs']}ms  ${grader['costUsd']:.4f}"
        ),
        (
            f"voicecheck: {len(vc.get('items') or [])} flagged / "
            f"{vc.get('checked', 0)} sentences"
        ),
        "",
        "Dimensions (1-5):",
    ]
    for dim in DIMENSIONS:
        lines.append(f"  {dim:30} {dims[dim]}/5")
    lines.extend([
        "",
        f"Summary: {grade['summary']}",
        f"Anti-gaming: {grade['anti_gaming_assessment']}",
    ])
    if grade["strengths"]:
        lines.append("")
        lines.append("Strengths:")
        for item in grade["strengths"][:5]:
            if isinstance(item, dict):
                lines.append(f"  - \"{item.get('quote', '')}\" — {item.get('reason', '')}")
            else:
                lines.append(f"  - {item}")
    if grade["issues"]:
        lines.append("")
        lines.append(f"Issues ({len(grade['issues'])}):")
        for item in grade["issues"]:
            if isinstance(item, dict):
                lines.append(f"  - [{item.get('issue', 'issue')}] \"{item.get('quote', '')}\"")
                if item.get("why_it_breaks_spirit"):
                    lines.append(f"    why: {item['why_it_breaks_spirit']}")
                if item.get("suggested_rewrite"):
                    lines.append(f"    rewrite: {item['suggested_rewrite']}")
            else:
                lines.append(f"  - {item}")
    lines.extend(["", f"Artifacts: {report['paths']['outDir']}"])
    return "\n".join(lines)


def evaluate_calibration_results(anchor_results: list[dict]) -> dict:
    """Validate judge scores against anchored score bands, verdicts, anti-gaming, and rank order."""
    failures: list[str] = []
    by_id = {r["id"]: r for r in anchor_results}

    for res in anchor_results:
        aid = res["id"]
        score = int(res["grade"]["overall_score"])
        verdict = res["grade"]["verdict"]
        vc_flags = int(res["voicecheckFlags"])
        min_s = res.get("minScore")
        max_s = res.get("maxScore")
        if min_s is not None and score < min_s:
            failures.append(f"{aid}: score {score} < minScore {min_s}")
        if max_s is not None and score > max_s:
            failures.append(f"{aid}: score {score} > maxScore {max_s}")
        exp_verdict = res.get("expectedVerdict")
        if exp_verdict and verdict != exp_verdict:
            failures.append(f"{aid}: verdict {verdict!r} != expected {exp_verdict!r}")
        max_vc = res.get("maxVoicecheckFlags")
        if max_vc is not None and vc_flags > max_vc:
            failures.append(f"{aid}: voicecheck flags {vc_flags} > maxVoicecheckFlags {max_vc}")

    # Strict monotonic ordering across rankOrder tiers.
    ranked = [r for r in anchor_results if r.get("rankOrder") is not None]
    for a in ranked:
        for b in ranked:
            if a["rankOrder"] < b["rankOrder"]:
                sa = int(a["grade"]["overall_score"])
                sb = int(b["grade"]["overall_score"])
                if not (sa < sb):
                    failures.append(
                        f"rank order violated: {a['id']} (rank {a['rankOrder']}, score {sa}) "
                        f"not < {b['id']} (rank {b['rankOrder']}, score {sb})"
                    )

    # Explicit rankBelow checks (e.g., anti-gaming trap < crisp-human).
    for res in anchor_results:
        sa = int(res["grade"]["overall_score"])
        for higher_id in res.get("rankBelow") or []:
            other = by_id.get(higher_id)
            if other is None:
                continue
            sb = int(other["grade"]["overall_score"])
            if not (sa < sb):
                failures.append(
                    f"rankBelow violated: {res['id']} (score {sa}) not < {higher_id} (score {sb})"
                )

    return {"passed": not failures, "failures": failures}


def run_judge_calibration(args: argparse.Namespace) -> int:
    """Validate the configured grader model against anchored reference drafts."""
    try:
        with open(args.anchors, encoding="utf-8") as f:
            anchors = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError) as error:
        print(f"writing_eval.py: cannot read anchors ({error})", file=sys.stderr)
        return 2
    if not anchors:
        print("writing_eval.py: anchors file is empty", file=sys.stderr)
        return 2

    out_dir = (
        os.path.abspath(args.out_dir)
        if args.out_dir
        else tempfile.mkdtemp(prefix="agent-voice-judge-cal-")
    )
    os.makedirs(out_dir, exist_ok=True)
    grader_cmd = build_pi_command(
        model=args.grader_model,
        tools="read",
        thinking=args.grader_thinking,
    )

    def grade_anchor(anchor: dict) -> dict:
        aid = anchor["id"]
        sub_dir = os.path.join(out_dir, aid)
        os.makedirs(sub_dir, exist_ok=True)
        brief_path = os.path.join(sub_dir, "brief.md")
        draft_path = os.path.join(sub_dir, "draft.md")
        grade_path = os.path.join(sub_dir, "grade.json")
        vc_path = os.path.join(sub_dir, "voicecheck.json")
        with open(brief_path, "w", encoding="utf-8") as f:
            f.write(anchor["brief"])
        with open(draft_path, "w", encoding="utf-8") as f:
            f.write(anchor["draft"])
        vc_report = run_voicecheck_json(draft_path)
        with open(vc_path, "w", encoding="utf-8") as f:
            json.dump(vc_report, f, indent=2)
        grader_meta, _, _ = run_pi_agent(
            grader_cmd,
            prompt=build_grader_prompt(brief_path, draft_path),
            cwd=sub_dir,
            timeout=args.timeout,
        )
        grade = validate_grade(extract_json_object(grader_meta["finalText"]))
        with open(grade_path, "w", encoding="utf-8") as f:
            json.dump(grade, f, indent=2)
        return {
            "id": aid,
            "tier": anchor.get("tier", aid),
            "rankOrder": anchor.get("rankOrder"),
            "rankBelow": anchor.get("rankBelow"),
            "minScore": anchor.get("minScore"),
            "maxScore": anchor.get("maxScore"),
            "expectedVerdict": anchor.get("expectedVerdict"),
            "maxVoicecheckFlags": anchor.get("maxVoicecheckFlags"),
            "voicecheckFlags": len(vc_report.get("items") or []),
            "grade": grade,
            "grader": {k: v for k, v in grader_meta.items() if k != "finalText"},
        }

    started = time.monotonic()
    try:
        with ThreadPoolExecutor(max_workers=min(4, len(anchors))) as pool:
            anchor_results = list(pool.map(grade_anchor, anchors))
    except (RuntimeError, subprocess.TimeoutExpired, ValueError, OSError) as error:
        print(f"writing_eval.py: judge calibration failed ({error})", file=sys.stderr)
        return 2
    elapsed_ms = int((time.monotonic() - started) * 1000)

    cal = evaluate_calibration_results(anchor_results)
    total_cost = round(sum(float(r["grader"].get("costUsd") or 0.0) for r in anchor_results), 6)
    report = {
        "mode": "calibrate-judge",
        "passed": cal["passed"],
        "failures": cal["failures"],
        "graderModel": args.grader_model,
        "graderThinking": args.grader_thinking,
        "elapsedMs": elapsed_ms,
        "costUsd": total_cost,
        "outDir": out_dir,
        "anchors": anchor_results,
    }
    with open(os.path.join(out_dir, "calibration.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    if args.json:
        print(json.dumps(report, indent=2))
        return 0 if cal["passed"] else 1

    status = "PASS" if cal["passed"] else "FAIL"
    print(
        f"{status}  judge calibration ({len(anchor_results)} anchors, "
        f"{args.grader_model} thinking={args.grader_thinking}, {elapsed_ms}ms, ${total_cost:.4f})"
    )
    print(f"  {'anchor':14} {'score':>5} {'band':>7} {'verdict':>7} {'vcFlags':>7}  anti-gaming / summary")
    for res in anchor_results:
        band = f"{res.get('minScore', '?')}-{res.get('maxScore', '?')}"
        summary = (res["grade"].get("anti_gaming_assessment") or res["grade"]["summary"])[:72]
        print(
            f"  {res['id']:14} {res['grade']['overall_score']:>3}/10 {band:>7} "
            f"{res['grade']['verdict']:>7} {res['voicecheckFlags']:>7}  {summary}"
        )
    if cal["failures"]:
        print("\nCalibration failures:")
        for msg in cal["failures"]:
            print(f"  - {msg}")
    print(f"\nArtifacts: {out_dir}")
    return 0 if cal["passed"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="writing_eval.py",
        description="End-to-end writing evaluation: draft with agent-voice, then grade adherence to its spirit.",
    )
    parser.add_argument(
        "--scenario",
        choices=sorted(SCENARIOS),
        default="webhook-dispatcher",
        help="Built-in writing brief scenario (default: webhook-dispatcher).",
    )
    parser.add_argument(
        "--brief-file",
        metavar="PATH",
        help="Custom Markdown brief file instead of a built-in scenario.",
    )
    parser.add_argument(
        "--writer-model",
        default=DEFAULT_WRITER_MODEL,
        help=f"Pi model ID for the writer agent (default: {DEFAULT_WRITER_MODEL}).",
    )
    parser.add_argument(
        "--writer-thinking",
        default=DEFAULT_WRITER_THINKING,
        help=f"Thinking level for the writer agent (default: {DEFAULT_WRITER_THINKING}).",
    )
    parser.add_argument(
        "--grader-model",
        default=DEFAULT_GRADER_MODEL,
        help=f"Pi model ID for the grader agent (default: {DEFAULT_GRADER_MODEL}).",
    )
    parser.add_argument(
        "--grader-thinking",
        default=DEFAULT_GRADER_THINKING,
        help=f"Thinking level for the grader agent (default: {DEFAULT_GRADER_THINKING}).",
    )
    parser.add_argument(
        "--min-words",
        type=int,
        default=None,
        help=f"Minimum word count required for a non-trivial draft (default: scenario-specific or {DEFAULT_MIN_WORDS}).",
    )
    parser.add_argument(
        "--calibrate-judge",
        action="store_true",
        help="Validate the grader model against anchored reference drafts (including an anti-gaming trap).",
    )
    parser.add_argument(
        "--anchors",
        default=DEFAULT_ANCHORS,
        metavar="PATH",
        help="Path to judge calibration anchors JSONL (used with --calibrate-judge).",
    )
    parser.add_argument(
        "--pass-score",
        type=int,
        default=DEFAULT_PASS_SCORE,
        help=f"Minimum overall spirit score (1-10) required to pass (default: {DEFAULT_PASS_SCORE}).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"Per-agent subprocess timeout in seconds (default: {DEFAULT_TIMEOUT}).",
    )
    parser.add_argument(
        "--out-dir",
        metavar="DIR",
        help="Directory to store brief.md, draft.md, grade.json, voicecheck.json, and report.json.",
    )
    parser.add_argument("--json", action="store_true", help="Print full machine-readable JSON report.")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    if not shutil.which("pi"):
        print("writing_eval.py: requires `pi` on PATH", file=sys.stderr)
        return 2
    if not os.environ.get("AI_GATEWAY_API_KEY", "").strip():
        print("writing_eval.py: requires AI_GATEWAY_API_KEY", file=sys.stderr)
        return 2

    if args.calibrate_judge:
        return run_judge_calibration(args)

    if args.brief_file:
        try:
            with open(args.brief_file, encoding="utf-8") as f:
                brief_text = f.read()
        except OSError as error:
            print(f"writing_eval.py: cannot read brief ({error})", file=sys.stderr)
            return 2
        scenario_name = os.path.basename(args.brief_file)
        min_words = args.min_words if args.min_words is not None else DEFAULT_MIN_WORDS
    else:
        scenario = SCENARIOS[args.scenario]
        brief_text = scenario["brief"]
        scenario_name = args.scenario
        min_words = args.min_words if args.min_words is not None else int(scenario.get("min_words", DEFAULT_MIN_WORDS))

    out_dir = (
        os.path.abspath(args.out_dir)
        if args.out_dir
        else tempfile.mkdtemp(prefix="agent-voice-writing-eval-")
    )
    os.makedirs(out_dir, exist_ok=True)
    brief_path = os.path.join(out_dir, "brief.md")
    draft_path = os.path.join(out_dir, "draft.md")
    grade_path = os.path.join(out_dir, "grade.json")
    vc_path = os.path.join(out_dir, "voicecheck.json")
    report_path = os.path.join(out_dir, "report.json")

    with open(brief_path, "w", encoding="utf-8") as f:
        f.write(brief_text)

    writer_cmd = build_pi_command(
        model=args.writer_model,
        tools="read,write,edit,bash",
        skill_dir=SKILL_DIR,
        thinking=args.writer_thinking,
    )
    try:
        writer_meta, _, _ = run_pi_agent(
            writer_cmd,
            prompt=build_writer_prompt(brief_path, draft_path),
            cwd=out_dir,
            timeout=args.timeout,
        )
    except (RuntimeError, subprocess.TimeoutExpired, OSError) as error:
        print(f"writing_eval.py: writer failed ({error})", file=sys.stderr)
        return 2

    if not os.path.exists(draft_path):
        print(f"writing_eval.py: writer did not create {draft_path}", file=sys.stderr)
        return 1
    with open(draft_path, encoding="utf-8") as f:
        draft_text = f.read()
    word_count = count_words(draft_text)

    try:
        vc_report = run_voicecheck_json(draft_path)
    except (RuntimeError, subprocess.TimeoutExpired, ValueError, OSError) as error:
        print(f"writing_eval.py: voicecheck failed ({error})", file=sys.stderr)
        return 2
    with open(vc_path, "w", encoding="utf-8") as f:
        json.dump(vc_report, f, indent=2)

    grader_cmd = build_pi_command(
        model=args.grader_model,
        tools="read",
        thinking=args.grader_thinking,
    )
    try:
        grader_meta, _, _ = run_pi_agent(
            grader_cmd,
            prompt=build_grader_prompt(brief_path, draft_path),
            cwd=out_dir,
            timeout=args.timeout,
        )
        grade = validate_grade(extract_json_object(grader_meta["finalText"]))
    except (RuntimeError, subprocess.TimeoutExpired, ValueError, OSError) as error:
        print(f"writing_eval.py: grader failed ({error})", file=sys.stderr)
        return 2
    with open(grade_path, "w", encoding="utf-8") as f:
        json.dump(grade, f, indent=2)

    passed = (
        word_count >= min_words
        and grade["verdict"] == "pass"
        and grade["overall_score"] >= args.pass_score
    )
    report = {
        "passed": passed,
        "scenario": scenario_name,
        "wordCount": word_count,
        "minWords": min_words,
        "passScore": args.pass_score,
        "writerModel": args.writer_model,
        "graderModel": args.grader_model,
        "graderThinking": args.grader_thinking,
        "writer": {k: v for k, v in writer_meta.items() if k != "finalText"},
        "grader": {k: v for k, v in grader_meta.items() if k != "finalText"},
        "voicecheck": {
            "ok": vc_report.get("ok"),
            "checked": vc_report.get("checked"),
            "scored": vc_report.get("scored"),
            "items": vc_report.get("items", []),
        },
        "grade": grade,
        "paths": {
            "outDir": out_dir,
            "brief": brief_path,
            "draft": draft_path,
            "grade": grade_path,
            "voicecheck": vc_path,
            "report": report_path,
        },
    }
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_report(report))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
