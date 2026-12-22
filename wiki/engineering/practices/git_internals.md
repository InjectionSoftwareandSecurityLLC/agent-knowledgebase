---
title: Git Internals
summary: "How Git stores history: content-addressed objects (blob, tree, commit, tag), references, HEAD, the index, packfiles, and why that makes most operations cheap and recoverable."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/use_git/SKILL.md
external: []
last_verified: 2026-12-11
---

# Git Internals

> **In short:** Git is a content-addressable object store with a small set of named pointers on top. A commit points to a tree, a tree points to blobs and other trees, and a branch is just a file holding one commit's ID. Knowing this makes rebase, reset and recovery predictable instead of frightening.

The Pro Git book puts the idea in one line: Git is a content-addressable filesystem.[^objects] You give it content, it hands back a key derived from that content, and you use the key to get the content back. Everything else, branches, merges, history, is built from that.

## The four object types

Every object is stored under the hash of its content plus a small header. By default that hash is SHA-1; the book describes the object file as named by the SHA-1 checksum of the content and its header, with the first two characters as a directory and the remaining 38 as the file name.[^objects]

| Object | Holds | Analogy |
|---|---|---|
| Blob | The bytes of one file, with no name | File contents |
| Tree | A list of names, modes, and the IDs of blobs and sub-trees | A directory |
| Commit | A tree ID, parent commit IDs, author, committer, message | A snapshot with a parent |
| Tag | A name for an object, with a tagger, date and message (an annotated tag) | A label |

The book describes trees as corresponding to Unix directory entries and blobs as corresponding more or less to inodes or file contents.[^objects] A tag object is much like a commit object, with a tagger, a date, a message and a pointer, and it usually points to a commit.[^refs]

Two consequences follow for files. A file's name is stored in the tree, not the blob, so renaming a file creates no new blob. And because the ID depends on the content, identical files share one blob, and changing any byte anywhere changes every ID above it.

A commit is a snapshot, not a diff: the book describes a commit object as specifying the top-level tree for the snapshot of the project, plus its parents and author information.[^objects] Git computes differences when you ask; unchanged files are shared because identical content has one blob.

## Seeing it with plumbing commands

Git has *porcelain* commands for daily use and *plumbing* commands that expose the machinery.[^plumb] This block builds a commit using only plumbing, in a throwaway repository.

<!-- check: run -->
```sh
set -e
cd "$(mktemp -d)"
git init -q
git config user.name demo && git config user.email demo@example.com
printf 'hello\n' | git hash-object --stdin
echo "version 1" > notes.txt
git add notes.txt
tree=$(git write-tree)
echo "tree type: $(git cat-file -t "$tree")"
git cat-file -p "$tree" | awk '{print $1, $2, $4}'
commit=$(git commit-tree "$tree" -m "first")
echo "commit type: $(git cat-file -t "$commit")"
git update-ref refs/heads/main "$commit"
git symbolic-ref HEAD refs/heads/main
git log --format=%s
cat .git/HEAD
```

<!-- check: output -->
```text
ce013625030ba8dba906f756967f9e9ca394464a
tree type: tree
100644 blob notes.txt
commit type: commit
first
ref: refs/heads/main
```

The first line is the blob ID for the five bytes `hello` and a newline. It is the same on every machine, which is the point of content addressing.

## References: names for commits

Objects are immutable and have unreadable names. A *reference* is a small file that gives a readable name to a commit ID. Branches live under `refs/heads`, tags under `refs/tags`.[^refs] A branch is therefore just a small file naming one commit, which is why creating one is cheap.

`HEAD` is usually a *symbolic reference*, a pointer to another reference, naming the branch you are on. In rare cases it holds a commit ID directly, which is the "detached HEAD" state you get by checking out a tag, a commit or a remote branch.[^refs] Commits made while detached belong to no branch, so move to a branch with `git switch -c <name>` before you lose track of them.

## The index and the working tree

Three places hold your files: the working tree (what you edit), the index or staging area (what the next commit will contain), and the object database (what has been committed). `git add` writes blobs and updates the index, and `git commit` turns the index into a tree and a commit. That is why you can stage part of a file, and why `git status` compares two pairs of things.

## Packfiles and garbage collection

Loose objects are one file each. For storage and transfer Git packs many objects into one file and stores similar objects as deltas against each other.[^pack] `git gc` also removes unreachable objects, but by default it prunes only loose objects older than two weeks.[^gc] The reflog, covered in [Git Workflows and History](git_workflows_and_history.md), keeps recent history reachable for longer still.

## The hash function

SHA-1 is the default object format. `git init --object-format=sha256` selects SHA-256, but the manual notes that at present there is no interoperability between the two formats.[^init] The project picked SHA-256 as the successor in late 2018 and documented a transition plan.[^hash] The project's breaking-changes document says there is no plan to deprecate the `sha1` object format at this point in time.[^breaking] In practice, most hosts and tools still expect SHA-1 repositories, so check that your host supports SHA-256 before you try it.

## What the model explains

- **Rebase does not move commits.** The manual describes it as reapplying commits on top of another base tip.[^rebase] A commit's ID covers its parent, so reapplied commits are new objects with new IDs, and the old ones stay in the store until garbage collection.
- **Reset moves a branch pointer.** It rewrites a file under `refs/heads`, plus optionally the index and working tree.
- **Nothing is lost quickly.** Unreachable commits remain in the object store, so a mistaken reset is usually recoverable.
- **Tags and branches are the same kind of thing,** a name for a commit, except that a branch moves when you commit and a tag normally does not.

## References

[^objects]: Scott Chacon and Ben Straub, *Pro Git*, 2nd ed., "Git Objects" (section 10.2). https://git-scm.com/book/en/v2/Git-Internals-Git-Objects (accessed 2026-12-11).
[^plumb]: Scott Chacon and Ben Straub, *Pro Git*, 2nd ed., "Plumbing and Porcelain" (section 10.1). https://git-scm.com/book/en/v2/Git-Internals-Plumbing-and-Porcelain (accessed 2026-12-11).
[^refs]: Scott Chacon and Ben Straub, *Pro Git*, 2nd ed., "Git References" (section 10.3). https://git-scm.com/book/en/v2/Git-Internals-Git-References (accessed 2026-12-11).
[^pack]: Scott Chacon and Ben Straub, *Pro Git*, 2nd ed., "Packfiles" (section 10.4). https://git-scm.com/book/en/v2/Git-Internals-Packfiles (accessed 2026-12-11).
[^init]: The Git Project, *git-init*, Git documentation. https://git-scm.com/docs/git-init (accessed 2026-12-11).
[^hash]: The Git Project, *hash-function-transition*, Git documentation. https://git-scm.com/docs/hash-function-transition (accessed 2026-12-11).
[^gc]: The Git Project, *git-gc*, Git documentation. https://git-scm.com/docs/git-gc (accessed 2026-12-11).
[^rebase]: The Git Project, *git-rebase*, Git documentation. https://git-scm.com/docs/git-rebase (accessed 2026-12-11).
[^breaking]: The Git Project, *BreakingChanges*, Git documentation. https://git-scm.com/docs/BreakingChanges (accessed 2026-12-11).
