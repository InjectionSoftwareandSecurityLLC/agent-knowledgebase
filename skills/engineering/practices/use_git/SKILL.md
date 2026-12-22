---
name: use_git
description: >
  Everyday and recovery Git practice: committing, branching, integrating,
  rewriting history safely, and undoing mistakes. Use whenever an agent or
  person commits, rebases, resets, tags, or recovers lost work in any repo.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/git_internals.md
  - ../../../../wiki/engineering/practices/git_workflows_and_history.md
  - ../../../../wiki/engineering/practices/code_review.md
external: []
---

# Use Git

**Use this when:** committing, branching, merging, rebasing, tagging, or undoing something in any Git repository. Scope: universal; a project's own branching and message conventions win.

## Rules
- **Look before you act.** Run `git status` and `git branch --show-current` before any command that moves or discards work.
- **Never push without the maintainer's go-ahead.** Each push needs its own authorization, in any project.
- **No `--force`.** To publish a rewritten branch, use `git push --force-with-lease`, and `git fetch` first so the lease is current. Never force-push a shared branch such as `main`.
- **Rewrite only your own unpublished history.** Do not rebase commits other people may have built on. Shared branches only grow; undo with `git revert`.
- **Destructive commands need a clean tree or a stash:** `git reset --hard`, `git checkout -- <path>`, `git restore <path>`, `git clean -fd`. Uncommitted edits they remove are not recoverable.
- **One logical change per commit,** with a message that says why. Do not mix a refactor with a behaviour change.
- **Every commit builds and passes tests,** so `git bisect` works.
- **Stage deliberately:** `git add -p` or named paths. Not `git add -A` without reading `git status` first.
- **Never commit secrets.** If one is committed, rotate it; removing it from history is not enough.
- **Tags for releases are annotated** (`git tag -a v1.2.3 -m "..."`) and are never moved after publishing.
- **Hooks and signing are not skipped** (`--no-verify`, `--no-gpg-sign`) unless the maintainer says so.

## Steps
1. Start work on a branch: `git switch -c <name>`.
2. Commit in small steps: `git add <paths>`, `git commit -m "<why>"`.
3. Fix an earlier commit of your own branch: `git commit --fixup=<hash>`, then `git rebase --autosquash <base>`.
4. Bring in the base: `git fetch`, then `git rebase origin/main` (private branch) or `git merge origin/main` (shared branch).
5. Check what will land: `git log --oneline origin/main..HEAD` and `git diff origin/main...HEAD`.
6. Ask before pushing. After an approved push of a rewritten branch: `git push --force-with-lease`.

## Recovering
1. Find the lost state: `git reflog` (entries last 90 days by default, unreachable ones 30).
2. Inspect it: `git show <hash>` or `git switch -c rescue <hash>`.
3. Undo a bad reset or rebase: `git reset --hard <hash-from-reflog>` or `git reset --hard ORIG_HEAD`, only after the tree is clean.
4. Undo a shared commit: `git revert <hash>`; for a merge commit `git revert -m 1 <hash>`.
5. Find the commit that broke something: `git bisect start <bad> <good>`, then `git bisect run <script>`, then `git bisect reset`.

## Decisions
- **Merge style: squash and merge is the house default** (maintainer, 2026-12-11) — one commit per pull request, a clean linear history, easy to revert. Override it per repo: use a merge commit or rebase-and-merge where each commit is meaningful and worth keeping, or where the repo already settled on another style. Follow a repo's established choice over the default.
- If a rebase conflicts repeatedly → `git rebase --abort`, then merge instead.
- If you are on a detached HEAD with new commits → `git switch -c <name>` before leaving.
- If you need a second branch checked out now → `git worktree add <path> <branch>` rather than stashing.
- If unsure → grill the maintainer.
