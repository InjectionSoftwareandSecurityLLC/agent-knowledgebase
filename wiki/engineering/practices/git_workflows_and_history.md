---
title: Git Workflows and History
summary: "How teams use branches, merges and rebases, what each way of integrating leaves in history, how to recover from mistakes with the reflog, and the safe way to force-push."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/use_git/SKILL.md
external: []
last_verified: 2026-12-11
---

# Git Workflows and History

> **In short:** Pick how work reaches the main branch (merge commit, squash, or rebase) and use it consistently. Rewrite only history that nobody else has. Force-push a rewritten branch with `--force-with-lease`, never plain `--force`. When you make a mistake, the reflog almost always has the way back.

[Git Internals](git_internals.md) explains the model. This page is about habits: how branches are used, what the choices leave behind in history, and how to undo things.

## Ways to integrate a branch

There are three, and each leaves a different history. GitHub's documentation describes them for pull requests.[^prmerge]

| Method | Result on the base branch | Choose it when |
|---|---|---|
| Merge commit | Every commit from the branch, plus an explicit merge point | The branch's own history is meaningful, or you want complete history |
| Squash and merge | The whole branch as one commit | A pull request is one logical change, especially with many small fixup commits |
| Rebase and merge | Each commit added without a merge commit, for a linear history | You want linear history and the commits are already clean |

The documentation states the trade-off for squashing plainly: the history is concise and easy to scan, but the intermediate commits are not kept as separate commits on the base branch.[^prmerge] A consequence worth knowing is that after a squash, `git bisect` can only point at the whole change, not at the step inside it.

## Rebase and its one rule

`git rebase` is documented as reapplying commits on top of another base tip.[^rebase] The result is a straight line of history, which is easy to read and bisect. Because the commits are recreated, their IDs change. Pro Git sums up the drawback in one line: do not rebase commits that exist outside your repository and that people may have based work on.[^perils]

So the working rule is: rewrite your own unpublished or private branch freely, and treat shared branches as append-only.

## Force-pushing safely

After rebasing a branch you already published, an ordinary push is refused because it is not a fast-forward. The tempting fix is plain `--force`, which the manual says can cause the remote repository to lose commits, such as a colleague's work pushed to the same branch in the meantime.[^push] The safer option is `--force-with-lease`. It overrides the check only if the remote ref still points where you expect, and fails otherwise, which the manual compares to taking a lease on the ref without locking it.[^push]

There is a catch. A bare `--force-with-lease` compares against your remote-tracking branch, so anything that runs a background fetch updates that value and defeats the check. The manual's answers are to name the expected commit explicitly (`--force-with-lease=<ref>:<expect>`) or to add `--force-if-includes`, which verifies that updates from the remote have been integrated locally before allowing the forced update.[^push]

Also protect shared branches on the server so a force push is impossible there at all; that is a setting in the hosting service, not in Git.

## Recovering: the reflog

Git records movements of `HEAD` and of branch tips in the *reflog*. After a bad `reset --hard`, a botched rebase, or deleting a branch, the old commit is usually still in the object store, and the reflog tells you where it was. Entries expire. By default reachable entries are pruned after 90 days and unreachable ones after 30, set by `gc.reflogExpire` and `gc.reflogExpireUnreachable`.[^reflog] So recovery works for a while, not forever.

<!-- check: run -->
```sh
set -e
cd "$(mktemp -d)"
git init -q -b main
[ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] || exit 1   # only ever reset a repo we just made
git config user.name demo && git config user.email demo@example.com
echo one > f.txt && git add f.txt && git commit -q -m one
echo two > f.txt && git commit -q -am two
git reset -q --hard HEAD~1
cat f.txt
git reflog --format='%gs' | head -3
git reset -q --hard 'HEAD@{1}'
cat f.txt
```

<!-- check: output -->
```text
one
reset: moving to HEAD~1
commit: two
commit (initial): one
two
```

The commit "two" was never deleted. The reset only moved the branch pointer, and the reflog still named the earlier position. The guard line makes sure the destructive reset runs only in the repository the block just created. It is a habit worth copying: check where you are before any `--hard`.

Work that was never committed is different. A `reset --hard` over uncommitted edits is not recorded anywhere, so commit or stash first.

## Undoing without rewriting

To undo a commit that is already shared, use `git revert`. It records new commits that reverse the earlier changes, so history only grows.[^revert] Reverting a merge commit needs `-m <parent-number>` to say which side is the mainline, because Git cannot otherwise know.[^revert]

## Working on several things at once

`git worktree add <path> <branch>` creates a linked working tree attached to the same repository.[^worktree] That lets you check out a second branch in another folder, for a review or an urgent fix, without disturbing the work in progress in the first. It is lighter than a second clone because the object store is shared.

## Perspectives: how long should a branch live?

**Trunk-based development.** Developers integrate small changes into one shared trunk. Short-lived branches are used for review and build checking, and feature flags hide work that is not ready.[^tbd] DORA's research lists trunk-based development among the capabilities that predict delivery performance, and describes practices such as three or fewer active branches and merging to trunk at least once a day.[^dorabtd] Martin Fowler goes further: in his article on continuous integration he calls a build on a feature branch only semi-integration, and says continuous integration and feature branching are in general mutually exclusive.[^ci]

**Longer-lived branches.** A release branch per supported version, or a branch per large feature, fits products that must patch several versions at once. They cost more in merge conflicts and delay feedback; that is the cost the trunk-based view points at.

Which is right depends on how you ship. A library with several supported releases will keep release branches; a web service that deploys continuously rarely needs them. See [Deployment Strategies](../build_and_release/deployment_strategies.md) for flags and rollback.

## Commit hygiene

- **One logical change per commit,** with a message that says why: a short subject line, a blank line, then the reason.
- **Do not mix refactoring and behaviour changes;** see [Refactoring](refactoring.md).
- **Keep every commit building,** or bisection stops working.
- **Structured messages are optional.** The Conventional Commits convention makes messages machine-readable, which allows automatic version bumps; see [Versioning and Changelogs](../build_and_release/versioning_and_changelogs.md).
- **Never commit secrets.** Removing a leaked key from history does not make it safe; rotate it.

## References

[^prmerge]: GitHub, *About pull request merges*, GitHub Docs. https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/incorporating-changes-from-a-pull-request/about-pull-request-merges (accessed 2026-12-11).
[^rebase]: The Git Project, *git-rebase*, Git documentation. https://git-scm.com/docs/git-rebase (accessed 2026-12-11).
[^perils]: Scott Chacon and Ben Straub, *Pro Git*, 2nd ed., "Rebasing", section The Perils of Rebasing. https://git-scm.com/book/en/v2/Git-Branching-Rebasing (accessed 2026-12-11).
[^push]: The Git Project, *git-push*, options `--force` and `--force-with-lease`, Git documentation. https://git-scm.com/docs/git-push (accessed 2026-12-11).
[^reflog]: The Git Project, *git-reflog*, Git documentation. https://git-scm.com/docs/git-reflog (accessed 2026-12-11).
[^revert]: The Git Project, *git-revert*, Git documentation. https://git-scm.com/docs/git-revert (accessed 2026-12-11).
[^worktree]: The Git Project, *git-worktree*, Git documentation. https://git-scm.com/docs/git-worktree (accessed 2026-12-11).
[^tbd]: Paul Hammant, *Trunk Based Development: Introduction*. https://trunkbaseddevelopment.com/ (accessed 2026-12-11).
[^dorabtd]: DORA, *Capabilities: Trunk-based development*. https://dora.dev/capabilities/trunk-based-development/ (accessed 2026-12-11).
[^ci]: Martin Fowler, *Continuous Integration*, 2024. https://martinfowler.com/articles/continuousIntegration.html (accessed 2026-12-11).
