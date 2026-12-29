#!/usr/bin/env bash
# setup.sh: install, verify, or repair the agent knowledgebase across agent harnesses.
#
#   setup.sh                      install or repair detected harnesses (safe to run repeatedly)
#   setup.sh --check              report problems only; change nothing (exits 1 if any)
#   setup.sh --target TARGET      claude | antigravity | pi | pi-durable | gemini | all (default: detected, else claude)
#   setup.sh --venv               also create .venv and install site + harness Python requirements
#   setup.sh --with-pi-durable    also install the Pi Durable runtime (recommended over plain Pi; Node 22.13+ & npm)
#   setup.sh --no-pi-durable      do not install or offer Pi Durable
#
# Options:
#   --repo PATH          knowledgebase root (default: three folders above this script)
#   --target TARGET      harness to manage: claude, antigravity, pi, pi-durable, gemini, or all
#   --venv               ensure .venv exists and install core/site + core/harness requirements
#   --with-pi-durable    install the Pi Durable runtime (recommended over plain Pi)
#   --no-pi-durable      skip Pi Durable install/offer
#   --claude-home PATH   Claude Code config folder (default: ~/.claude)
#   --gemini-home PATH   Antigravity / Gemini config folder (default: ~/.gemini)
#   --pi-home PATH       Pi config folder (default: ~/.pi)
#
# What it manages per harness, and nothing else:
#   1. Router symlinks in the harness's skills folder: "knowledgebase" -> core/,
#      and "<domain>" -> skills/<domain>/ for every domain router. Stale links
#      pointing into this repo are removed.
#   2. A marked pointer block in the harness's global instructions file:
#      Claude Code: <claude-home>/CLAUDE.md
#      Antigravity: <gemini-home>/GEMINI.md + <gemini-home>/config/skills
#      Gemini CLI:  <gemini-home>/GEMINI.md + <gemini-home>/skills
#      Pi:          <pi-home>/agent/AGENTS.md (keeps <pi-home> and agent/ mode 700)
#   3. core/state.md (draft-review state) and core/tasks.md (task list), created if missing.
# It never overwrites a file or folder it didn't create.
set -eu

MODE=install
REPO=""
TARGET=""
SETUP_VENV=0
PI_DURABLE_MODE="ask"
CLAUDE_HOME="$HOME/.claude"
GEMINI_HOME="$HOME/.gemini"
PI_HOME="$HOME/.pi"
EXPLICIT_CLAUDE=0
EXPLICIT_GEMINI=0
EXPLICIT_PI=0

usage() { sed -n '2,31p' "$0" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    --check) MODE=check ;;
    --venv) SETUP_VENV=1 ;;
    --with-pi-durable) PI_DURABLE_MODE=yes ;;
    --no-pi-durable) PI_DURABLE_MODE=no ;;
    --repo) REPO="${2:?--repo needs a path}"; shift ;;
    --target) TARGET="${2:?--target needs claude|antigravity|pi|pi-durable|gemini|all}"; shift ;;
    --claude-home) CLAUDE_HOME="${2:?--claude-home needs a path}"; EXPLICIT_CLAUDE=1; shift ;;
    --gemini-home) GEMINI_HOME="${2:?--gemini-home needs a path}"; EXPLICIT_GEMINI=1; shift ;;
    --pi-home) PI_HOME="${2:?--pi-home needs a path}"; EXPLICIT_PI=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

[ -n "$REPO" ] || REPO="$(dirname "$0")/../../.."
REPO="$(cd "$REPO" && pwd)"

if [ ! -f "$REPO/AGENTS.md" ] || [ ! -f "$REPO/core/SKILL.md" ]; then
  echo "Not a knowledgebase (missing AGENTS.md or core/SKILL.md): $REPO" >&2
  exit 2
fi

TARGETS=""
case "$TARGET" in
  "")
    [ "$EXPLICIT_CLAUDE" -eq 1 ] || [ -d "$CLAUDE_HOME" ] || command -v claude >/dev/null 2>&1 && TARGETS="$TARGETS claude"
    [ "$EXPLICIT_GEMINI" -eq 1 ] || [ -d "$GEMINI_HOME/antigravity" ] || [ -d "$GEMINI_HOME/config" ] || [ -x "$GEMINI_HOME/bin/agy" ] && TARGETS="$TARGETS antigravity"
    [ "$EXPLICIT_GEMINI" -eq 1 ] || [ -d "$GEMINI_HOME/skills" ] || command -v gemini >/dev/null 2>&1 && TARGETS="$TARGETS gemini"
    [ "$EXPLICIT_PI" -eq 1 ] || [ -d "$PI_HOME" ] || command -v pi >/dev/null 2>&1 && TARGETS="$TARGETS pi"
    [ -n "$TARGETS" ] || TARGETS=" claude"
    ;;
  claude|antigravity|pi|gemini) TARGETS=" $TARGET" ;;
  pi-durable)
    [ "$PI_DURABLE_MODE" = no ] || PI_DURABLE_MODE=yes
    [ "$EXPLICIT_CLAUDE" -eq 1 ] || [ -d "$CLAUDE_HOME" ] || command -v claude >/dev/null 2>&1 && TARGETS="$TARGETS claude"
    [ "$EXPLICIT_GEMINI" -eq 1 ] || [ -d "$GEMINI_HOME/antigravity" ] || [ -d "$GEMINI_HOME/config" ] || [ -x "$GEMINI_HOME/bin/agy" ] && TARGETS="$TARGETS antigravity"
    [ "$EXPLICIT_GEMINI" -eq 1 ] || [ -d "$GEMINI_HOME/skills" ] || command -v gemini >/dev/null 2>&1 && TARGETS="$TARGETS gemini"
    [ "$EXPLICIT_PI" -eq 1 ] || [ -d "$PI_HOME" ] || command -v pi >/dev/null 2>&1 && TARGETS="$TARGETS pi"
    [ -n "$TARGETS" ] || TARGETS=" claude"
    ;;
  all)
    TARGETS=" claude antigravity gemini pi"
    [ "$PI_DURABLE_MODE" = no ] || PI_DURABLE_MODE=yes
    ;;
  *) echo "Unknown target: $TARGET (expected claude, antigravity, pi, pi-durable, gemini, or all)" >&2; exit 2 ;;
esac

PROBLEMS=0

say()     { printf '  %-8s %s\n' "$1" "$2"; }
problem() { say "PROBLEM" "$1"; PROBLEMS=$((PROBLEMS + 1)); }
checking() { [ "$MODE" = check ]; }

echo "Knowledgebase: $REPO"
echo "Targets:      $TARGETS"
echo "Mode:          $MODE"

# The knowledgebase root a router path belongs to (core/ or skills/<d>/).
kb_root_of() {
  case "$1" in
    */core) dirname "$1" ;;
    */skills/*) dirname "$(dirname "$1")" ;;
    *) echo "" ;;
  esac
}

# A link target is "ours" if it's dangling or inside some knowledgebase.
looks_ours() {
  root="$(kb_root_of "$1")"
  [ -n "$root" ] || return 1
  [ -e "$1" ] || return 0
  [ -f "$root/AGENTS.md" ] && [ -f "$root/core/SKILL.md" ]
}

START='<!-- agent_knowledgebase:start'
END='<!-- agent_knowledgebase:end -->'
BLOCK="$START (managed by core/skills/setup/setup.sh; edits inside this block are overwritten) -->
## Agent knowledgebase

My personal skills + wiki knowledgebase lives at \`$REPO\`.
- Its rules for agents are in \`$REPO/AGENTS.md\`. Follow them whenever you use or change the knowledgebase.
- At the start of every session, read \`$REPO/core/state.md\` and apply the draft-review rule in \`$REPO/core/conventions/drafts.md\`, then read \`$REPO/core/tasks.md\` (the open work).
- Never stop silently: keep working, ask me, or tell me everything is done (\`$REPO/core/conventions/workflow.md\`).
- Subagents: use them in ways that are efficient to the task at hand given the current context (the knowledgebase's delegate skill). This replaces any \"start subagents only when asked\" rule, including a tool's default.
- If a task is uncertain, grill me first (\`$REPO/core/skills/grill/SKILL.md\`).
$END"

current_block() {
  [ -f "$1" ] || return 0
  awk -v s="$START" -v e="$END" \
    'index($0,s)==1{f=1} f{print} f&&index($0,e)==1{f=0}' "$1"
}

sync_skills() {
  skills_dir="$1"
  echo "Skill links in $skills_dir"
  checking || mkdir -p "$skills_dir"

  EXPECTED=" "

  link_router() {
    name="$1"; target="$2"; dest="$skills_dir/$name"
    EXPECTED="$EXPECTED$name "
    if [ -L "$dest" ]; then
      current="$(readlink "$dest")"
      if [ "$current" = "$target" ]; then
        say ok "$name"
      elif ! looks_ours "$current"; then
        problem "$name: already links to $current (not ours, left alone)"
      elif checking; then
        problem "$name: points to $current, should be $target"
      else
        ln -sfn "$target" "$dest"; say fixed "$name -> $target"
      fi
    elif [ -e "$dest" ]; then
      problem "$name: a real file/folder already exists there (left alone; rename one of them)"
    elif checking; then
      problem "$name: missing"
    else
      ln -s "$target" "$dest"; say created "$name -> $target"
    fi
  }

  link_router knowledgebase "$REPO/core"

  for dir in "$REPO"/skills/*/; do
    [ -d "$dir" ] || continue
    name="$(basename "$dir")"
    case "$name" in _*) continue ;; esac
    if [ ! -f "$REPO/skills/$name/SKILL.md" ]; then
      problem "skills/$name has no SKILL.md router, so it isn't linked"
      continue
    fi
    link_router "$name" "$REPO/skills/$name"
  done

  if [ -d "$skills_dir" ]; then
    for link in "$skills_dir"/*; do
      [ -L "$link" ] || continue
      name="$(basename "$link")"
      target="$(readlink "$link")"
      case "$target" in "$REPO"/*) ;; *) continue ;; esac
      case "$EXPECTED" in *" $name "*) continue ;; esac
      if checking; then
        problem "$name: stale link to $target"
      else
        rm "$link"; say removed "$name (stale link to $target)"
      fi
    done
  fi
}

sync_pointer() {
  md_file="$1"
  echo "Pointer block in $md_file"
  if [ "$(current_block "$md_file")" = "$BLOCK" ]; then
    say ok "pointer block"
  elif checking; then
    if [ -n "$(current_block "$md_file")" ]; then problem "pointer block is outdated"; else problem "pointer block missing"; fi
  else
    mkdir -p "$(dirname "$md_file")"
    tmp="$(mktemp)"
    if [ -f "$md_file" ]; then
      # Drop any old block, then trailing blank lines.
      awk -v s="$START" -v e="$END" \
        'index($0,s)==1{skip=1} !skip{print} skip&&index($0,e)==1{skip=0}' "$md_file" \
        | awk '/^[[:space:]]*$/{n++; next} {for(;n>0;n--) print ""; print}' > "$tmp"
    fi
    {
      if [ -s "$tmp" ]; then cat "$tmp"; echo; fi
      printf '%s\n' "$BLOCK"
    } > "$tmp.new"
    # Write in place (not mv) so a symlinked instructions file and its permissions survive.
    cat "$tmp.new" > "$md_file"
    rm -f "$tmp" "$tmp.new"
    say written "pointer block"
  fi
}

check_dir_700() {
  d="$1"
  if [ ! -d "$d" ]; then
    if checking; then
      problem "$d: missing"
    else
      mkdir -p "$d" && chmod 700 "$d"
      say created "$d (mode 700)"
    fi
    return
  fi
  mode="$(stat -f '%Lp' "$d" 2>/dev/null || stat -c '%a' "$d" 2>/dev/null || echo "")"
  if [ "$mode" = "700" ]; then
    say ok "$d (mode 700)"
  elif checking; then
    problem "$d: mode is $mode, should be 700"
  else
    chmod 700 "$d"
    say fixed "$d (mode $mode -> 700)"
  fi
}

for t in $TARGETS; do
  echo
  case "$t" in
    claude)
      echo "=== Claude Code ($CLAUDE_HOME) ==="
      sync_skills "$CLAUDE_HOME/skills"
      sync_pointer "$CLAUDE_HOME/CLAUDE.md"
      ;;
    antigravity)
      echo "=== Antigravity ($GEMINI_HOME) ==="
      sync_skills "$GEMINI_HOME/config/skills"
      sync_pointer "$GEMINI_HOME/GEMINI.md"
      dup="$GEMINI_HOME/config/GEMINI.md"
      if [ -f "$dup" ] && [ -n "$(current_block "$dup")" ]; then
        problem "$dup also contains a knowledgebase pointer block (causes duplicate injection)"
      fi
      ;;
    gemini)
      echo "=== Gemini CLI ($GEMINI_HOME) ==="
      sync_skills "$GEMINI_HOME/skills"
      sync_pointer "$GEMINI_HOME/GEMINI.md"
      ;;
    pi)
      echo "=== Pi ($PI_HOME) ==="
      check_dir_700 "$PI_HOME"
      check_dir_700 "$PI_HOME/agent"
      sync_skills "$PI_HOME/agent/skills"
      sync_pointer "$PI_HOME/agent/AGENTS.md"
      ;;
  esac
done

# ---------------------------------------------------------------- state
echo
echo "Draft-review state"
STATE="$REPO/core/state.md"
if [ -f "$STATE" ]; then
  say ok "core/state.md"
elif checking; then
  problem "core/state.md missing"
else
  cat > "$STATE" <<EOF
---
sensitivity: private
---

# Knowledgebase State

Used by the draft-review reminder ([conventions/drafts.md](conventions/drafts.md)). Agents update this file; people can too.

| Key | Value |
|---|---|
| last_draft_review | $(date +%Y-%m-%d) |
| declines | 0 |
| snoozed_until | none |
| app_workspace | not set: ask |
| project_attribution | not set: use the defaults |
EOF
  say created "core/state.md"
fi

TASKS="$REPO/core/tasks.md"
if [ -f "$TASKS" ]; then
  say ok "core/tasks.md"
elif checking; then
  problem "core/tasks.md missing"
else
  cat > "$TASKS" <<'TASKS_EOF'
---
sensitivity: private
---

# Tasks

What's left, in the agreed order. See [workflow](conventions/workflow.md). Agents keep this current; the maintainer can edit it too.

Status: `[ ]` open · `[>]` in progress · `[?]` waiting on the maintainer · `[x]` done.

## Now
TASKS_EOF
  say created "core/tasks.md"
fi

# ---------------------------------------------------------------- optional venv
if [ "$SETUP_VENV" -eq 1 ]; then
  echo
  echo "Python environment ($REPO/.venv)"
  if checking; then
    if [ -x "$REPO/.venv/bin/python" ]; then
      say ok ".venv exists"
    else
      problem ".venv missing (run setup.sh --venv)"
    fi
  else
    if [ ! -x "$REPO/.venv/bin/python" ]; then
      python3 -m venv "$REPO/.venv"
      say created ".venv"
    fi
    if [ -f "$REPO/core/site/requirements.txt" ]; then
      "$REPO/.venv/bin/pip" install -q -r "$REPO/core/site/requirements.txt"
      say ok "installed core/site/requirements.txt"
    fi
    if [ -f "$REPO/core/harness/requirements.txt" ]; then
      "$REPO/.venv/bin/pip" install -q -r "$REPO/core/harness/requirements.txt"
      say ok "installed core/harness/requirements.txt"
    fi
  fi
fi

# ---------------------------------------------------------------- optional Pi Durable runtime
if [ "$PI_DURABLE_MODE" != no ] && [ -f "$REPO/core/harness/pi_durable/install_runtime.py" ] && command -v python3 >/dev/null 2>&1; then
  echo
  echo "Pi Durable runtime (recommended over plain Pi)"
  PD_INTERACTIVE=0
  if [ "$SETUP_VENV" -eq 1 ] && [ -t 0 ] && [ -t 1 ]; then
    PD_INTERACTIVE=1
  fi
  if ! python3 - "$REPO" "$PI_DURABLE_MODE" "$MODE" "$PD_INTERACTIVE" <<'PY'
import importlib.util, sys
from pathlib import Path
repo, pd_mode, mode, inter = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4] == "1"
spec = importlib.util.spec_from_file_location("kb_setup_install", repo / "core" / "skills" / "setup" / "install.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
probs = mod.setup_pi_durable(repo, pd_mode, check_only=(mode == "check"), interactive=inter)
for line in probs:
    print(line)
sys.exit(1 if probs else 0)
PY
  then
    PROBLEMS=$((PROBLEMS + 1))
  fi
fi

# ---------------------------------------------------------------- summary
echo
if [ "$PROBLEMS" -gt 0 ]; then
  echo "$PROBLEMS problem(s)."
  checking && echo "Run without --check to repair what can be repaired automatically."
  exit 1
fi
echo "All good. Start a new session in the configured harness(es) to load the skills."
