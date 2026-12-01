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
echo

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
