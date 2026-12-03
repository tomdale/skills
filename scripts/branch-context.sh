#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: branch-context.sh [--base <branch>] [repo-path]

Print the current repository's branch context for ship-pr workflows:
- repo root
- current branch
- upstream
- base branch: --base when given (for a stacked PR, the branch below it),
  otherwise the repository's default branch
- ahead/behind counts
- working tree summary
- commits and diff stats relative to base
- GitHub repo, HEAD SHA, and precomputed #diff-<sha256> anchors for changed files
- open PR metadata and verified Vercel preview deployment URLs when available
EOF
}

base_override=""
repo_path=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --base)
      if [[ -z "${2:-}" ]]; then
        echo "error: --base requires a branch name" >&2
        exit 1
      fi
      base_override="$2"
      shift 2
      ;;
    --base=*)
      base_override="${1#--base=}"
      shift
      ;;
    *)
      repo_path="$1"
      shift
      ;;
  esac
done
repo_path="${repo_path:-$PWD}"

if [[ ! -d "$repo_path" ]]; then
  echo "error: repo path does not exist: $repo_path" >&2
  exit 1
fi

cd "$repo_path"

if ! git rev-parse --show-toplevel >/dev/null 2>&1; then
  echo "error: not a git repository: $repo_path" >&2
  exit 1
fi

repo_root="$(git rev-parse --show-toplevel)"
current_branch="$(git symbolic-ref --quiet --short HEAD 2>/dev/null || true)"
if [[ -z "$current_branch" ]]; then
  current_branch="DETACHED"
fi

remote_name=""
if git remote get-url origin >/dev/null 2>&1; then
  remote_name="origin"
else
  remote_name="$(git remote | head -n1 || true)"
fi

remote_url=""
github_repo="none"
if [[ -n "$remote_name" ]]; then
  remote_url="$(git remote get-url "$remote_name" 2>/dev/null || true)"
  case "$remote_url" in
    https://github.com/*|http://github.com/*)
      github_repo="${remote_url#*github.com/}"
      github_repo="${github_repo%.git}"
      ;;
    git@github.com:*)
      github_repo="${remote_url#git@github.com:}"
      github_repo="${github_repo%.git}"
      ;;
    ssh://git@github.com/*)
      github_repo="${remote_url#ssh://git@github.com/}"
      github_repo="${github_repo%.git}"
      ;;
  esac
fi

head_sha="$(git rev-parse HEAD 2>/dev/null || true)"
upstream_ref="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"

resolve_base_branch() {
  local remote="${1:-}"
  local branch=""

  if [[ -n "$remote" ]]; then
    branch="$(git symbolic-ref --quiet --short "refs/remotes/$remote/HEAD" 2>/dev/null || true)"
    branch="${branch#"$remote/"}"
  fi

  if [[ -z "$branch" ]] && git show-ref --verify --quiet refs/heads/main; then
    branch="main"
  fi
  if [[ -z "$branch" ]] && git show-ref --verify --quiet refs/heads/master; then
    branch="master"
  fi
  if [[ -z "$branch" ]] && [[ -n "$remote" ]] && git show-ref --verify --quiet "refs/remotes/$remote/main"; then
    branch="main"
  fi
  if [[ -z "$branch" ]] && [[ -n "$remote" ]] && git show-ref --verify --quiet "refs/remotes/$remote/master"; then
    branch="master"
  fi
  if [[ -z "$branch" ]] && [[ "$current_branch" != "DETACHED" ]]; then
    branch="$current_branch"
  fi

  printf '%s\n' "$branch"
}

if [[ -n "$base_override" ]]; then
  base_branch="$base_override"
else
  base_branch="$(resolve_base_branch "$remote_name")"
fi
base_ref=""

if [[ -n "$base_branch" && -n "$remote_name" ]] && git show-ref --verify --quiet "refs/remotes/$remote_name/$base_branch"; then
  base_ref="$remote_name/$base_branch"
elif [[ -n "$base_branch" ]] && git show-ref --verify --quiet "refs/heads/$base_branch"; then
  base_ref="$base_branch"
fi

behind_count="?"
ahead_count="?"
if [[ -n "$base_ref" ]]; then
  counts="$(git rev-list --left-right --count "$base_ref...HEAD" 2>/dev/null || true)"
  if [[ -n "$counts" ]]; then
    read -r behind_count ahead_count <<<"$counts"
  fi
fi

echo "repo_root=$repo_root"
echo "current_branch=$current_branch"
echo "remote=${remote_name:-none}"
echo "github_repo=${github_repo:-none}"
echo "upstream=${upstream_ref:-none}"
echo "head_sha=${head_sha:-none}"
echo "base_branch=${base_branch:-unknown}"
echo "base_ref=${base_ref:-unknown}"
echo "ahead_of_base=$ahead_count"
echo "behind_base=$behind_count"

pr_number="none"
pr_url="none"
vercel_previews=""

resolve_pr_and_previews() {
  if [[ "$github_repo" == "none" || "$current_branch" == "DETACHED" || "$current_branch" == "$base_branch" ]]; then
    return 0
  fi
  if ! command -v gh >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1; then
    return 0
  fi

  node - "$github_repo" "$current_branch" "${head_sha:-}" <<'NODE' 2>/dev/null || true
const { execFileSync } = require("node:child_process");

const [repo, branch, headSha] = process.argv.slice(2);

function runJson(cmd, args, timeout = 8000) {
  try {
    const out = execFileSync(cmd, args, {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
      timeout,
      maxBuffer: 16 * 1024 * 1024,
    });
    return JSON.parse(out);
  } catch {
    return null;
  }
}

function withHttps(raw) {
  if (!raw || typeof raw !== "string") return "";
  const trimmed = raw.trim();
  if (!trimmed) return "";
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
}

let prNumber = "none";
let prUrl = "none";
const rows = [];
const seenUrls = new Set();

function addRow(name, rootDir, url, status, source) {
  const normalized = withHttps(url);
  if (!normalized || seenUrls.has(normalized)) return;
  seenUrls.add(normalized);
  rows.push([
    String(name || "vercel").replace(/\s+/g, " "),
    String(rootDir || ".").replace(/\s+/g, " "),
    normalized,
    String(status || "unknown").replace(/\s+/g, " "),
    source,
  ].join("\t"));
}

const prs = runJson("gh", [
  "pr",
  "list",
  "--repo",
  repo,
  "--head",
  branch,
  "--state",
  "open",
  "--json",
  "number,url,comments",
  "--limit",
  "1",
]);

if (Array.isArray(prs) && prs.length > 0) {
  const pr = prs[0];
  if (pr && pr.number) prNumber = String(pr.number);
  if (pr && pr.url) prUrl = String(pr.url);
  for (const comment of pr?.comments || []) {
    const login = comment?.author?.login || "";
    if (login !== "vercel" && login !== "vercel[bot]") continue;
    const body = comment?.body || "";
    const match = body.match(/\[vc\]:\s*#[^:]+:([A-Za-z0-9+/=_-]+)/);
    let parsedFromPayload = false;
    if (match) {
      try {
        const decoded = Buffer.from(match[1], "base64").toString("utf8");
        const payload = JSON.parse(decoded);
        for (const project of payload?.projects || []) {
          if (!project?.previewUrl) continue;
          addRow(
            project.name || "vercel",
            project.rootDirectory || ".",
            project.previewUrl,
            project.nextCommitStatus || "unknown",
            "pr-comment",
          );
          parsedFromPayload = true;
        }
      } catch {
        // Fall through to markdown link parsing below.
      }
    }
    if (!parsedFromPayload) {
      for (const linkMatch of body.matchAll(/\[Preview\]\((https:\/\/[^)\s]+)\)/g)) {
        addRow("vercel", ".", linkMatch[1], "unknown", "pr-comment");
      }
    }
  }
}

if (rows.length === 0 && /^[0-9a-f]{40}$/i.test(headSha)) {
  const statuses = runJson("gh", [
    "api",
    `repos/${repo}/commits/${headSha}/statuses`,
  ]);
  const targets = [];
  const seenProjects = new Set();
  if (Array.isArray(statuses)) {
    for (const st of statuses) {
      const ctx = st?.context || "";
      if (ctx !== "Vercel" && !ctx.startsWith("Vercel – ") && !ctx.startsWith("Vercel - ")) {
        continue;
      }
      const targetUrl = st?.target_url || "";
      const m = targetUrl.match(/^https:\/\/vercel\.com\/([^/]+)\/([^/]+)\/([^/?#]+)/);
      if (!m) continue;
      const [, scope, project, dplSuffix] = m;
      const key = `${scope}/${project}`;
      if (seenProjects.has(key)) continue;
      seenProjects.add(key);
      targets.push({ scope, project, dplId: dplSuffix.startsWith("dpl_") ? dplSuffix : `dpl_${dplSuffix}`, state: st?.state || "unknown" });
      if (targets.length >= 5) break;
    }
  }

  for (const t of targets) {
    const inspected = runJson("vercel", ["inspect", t.dplId, "--scope", t.scope, "--json"]);
    if (inspected && typeof inspected === "object") {
      const alias = Array.isArray(inspected.aliases) && inspected.aliases.length > 0 ? inspected.aliases[0] : "";
      const url = alias || inspected.url || "";
      if (url) {
        addRow(
          inspected.name || t.project,
          ".",
          url,
          inspected.readyState || t.state,
          alias ? "vercel-alias" : "vercel-commit",
        );
      }
    }
  }

  if (rows.length === 0 && targets.length > 0) {
    const deployments = runJson("gh", [
      "api",
      `repos/${repo}/deployments?sha=${headSha}&per_page=10`,
    ]);
    if (Array.isArray(deployments)) {
      for (const dep of deployments) {
        if (dep?.environment !== "Preview" || !dep?.id) continue;
        const depStatuses = runJson("gh", [
          "api",
          `repos/${repo}/deployments/${dep.id}/statuses`,
        ]);
        if (Array.isArray(depStatuses)) {
          const hit = depStatuses.find((s) => s?.environment_url);
          if (hit?.environment_url) {
            addRow("vercel", ".", hit.environment_url, hit.state || "unknown", "gh-deployment");
            break;
          }
        }
      }
    }
  }
}

process.stdout.write(`PR_NUMBER\t${prNumber}\n`);
process.stdout.write(`PR_URL\t${prUrl}\n`);
for (const row of rows) {
  process.stdout.write(`PREVIEW\t${row}\n`);
}
NODE
}

while IFS=$'\t' read -r kind rest; do
  case "$kind" in
    PR_NUMBER) pr_number="$rest" ;;
    PR_URL) pr_url="$rest" ;;
    PREVIEW)
      if [[ -n "$vercel_previews" ]]; then
        vercel_previews+=$'\n'"$rest"
      else
        vercel_previews="$rest"
      fi
      ;;
  esac
done < <(resolve_pr_and_previews)

echo "pr_number=$pr_number"
echo "pr_url=$pr_url"
echo

if [[ -n "$vercel_previews" ]]; then
  echo "== vercel preview deployments =="
  echo "# project	root_directory	preview_url	status	source"
  printf '%s\n' "$vercel_previews"
  echo
fi

print_diff_anchors() {
  local range="$1"
  if command -v node >/dev/null 2>&1; then
    git diff -z --name-status "$range" | node -e '
      const crypto = require("node:crypto");
      const fs = require("node:fs");
      process.stdout.on("error", (err) => {
        if (err && err.code === "EPIPE") process.exit(0);
        throw err;
      });
      const buf = fs.readFileSync(0);
      const parts = buf.toString("utf8").split("\0");
      for (let i = 0; i < parts.length; ) {
        const status = parts[i++];
        if (!status) break;
        if (status.startsWith("R") || status.startsWith("C")) {
          const _oldPath = parts[i++];
          const newPath = parts[i++];
          if (newPath) {
            const h = crypto.createHash("sha256").update(newPath, "utf8").digest("hex");
            process.stdout.write(`${newPath}\t#diff-${h}\n`);
          }
        } else {
          const p = parts[i++];
          if (p) {
            const h = crypto.createHash("sha256").update(p, "utf8").digest("hex");
            process.stdout.write(`${p}\t#diff-${h}\n`);
          }
        }
      }
    '
  elif command -v python3 >/dev/null 2>&1; then
    git diff -z --name-status "$range" | python3 -c '
import hashlib, signal, sys
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
parts = sys.stdin.buffer.read().split(b"\0")
i = 0
while i < len(parts):
    status = parts[i].decode("utf-8", "surrogateescape")
    i += 1
    if not status:
        break
    if status.startswith(("R", "C")):
        i += 1
        path = parts[i] if i < len(parts) else b""
        i += 1
    else:
        path = parts[i] if i < len(parts) else b""
        i += 1
    if path:
        h = hashlib.sha256(path).hexdigest()
        sys.stdout.write(f"{path.decode(\"utf-8\", \"surrogateescape\")}\t#diff-{h}\n")
'
  elif command -v shasum >/dev/null 2>&1 || command -v sha256sum >/dev/null 2>&1; then
    local hash_cmd="sha256sum"
    if command -v shasum >/dev/null 2>&1; then
      hash_cmd="shasum -a 256"
    fi
    while IFS=$'\t' read -r status path1 path2; do
      [[ -z "$status" ]] && continue
      local target="$path1"
      if [[ "$status" == R* || "$status" == C* ]] && [[ -n "${path2:-}" ]]; then
        target="$path2"
      fi
      local h
      h="$(printf '%s' "$target" | $hash_cmd | awk '{print $1}')"
      printf '%s\t#diff-%s\n' "$target" "$h"
    done < <(git diff --name-status "$range")
  fi
}

echo "== git status --short --branch =="
git status --short --branch
echo

if [[ -n "$base_ref" ]]; then
  echo "== commits ahead of $base_ref =="
  git log --oneline --decorate --no-merges "$base_ref..HEAD" || true
  echo

  echo "== changed files vs $base_ref =="
  git diff --stat "$base_ref...HEAD" || true
  echo

  echo "== diff anchors vs $base_ref =="
  print_diff_anchors "$base_ref...HEAD" || true
  echo
fi

echo "== staged changes =="
git diff --cached --stat || true
echo

echo "== unstaged changes =="
git diff --stat || true
echo

echo "== recent commits =="
git log --oneline --decorate -10 || true
