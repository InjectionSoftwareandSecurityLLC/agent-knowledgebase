---
sensitivity: public
---

# Git

- **Commit automatically** after each finished piece of work: a skill written, an article finished, a grill session recorded, a restructure done.
- One piece of work per commit, with a message that says what changed and why, e.g. `wiki: add building_go_binaries article`.
- **Never push** to a remote without the maintainer's explicit OK. Pushing is the moment anything leaves the machine. **This holds in every project, and each push needs its own OK** (maintainer, 2026-12-10): approval for one push doesn't cover the next, even in the same repository, and a repository that publishes itself on push makes every push a release. The same goes for anything else that goes up: new repositories, releases, pull requests, uploads. Commit locally, say what's waiting, and ask. One exception: an automated job the maintainer has switched on may push to its own branches and open draft pull requests ([repo_automation](../../skills/engineering/build_and_release/repo_automation/SKILL.md)).
- **Look before committing:** `git diff --stat`. A file much larger than expected (e.g. a runaway extract) is a red flag.
- **If something was committed that shouldn't be stored** (a copy of a work, a secret, personal data): fix it in a new commit right away. If the bad commit hasn't been pushed, tell the maintainer and offer to rewrite the local history so it's gone entirely; do it only with their OK. Never rewrite history that has been pushed without the maintainer deciding how.
- Small, frequent commits mean any mistake, including a restructure that broke links, can be undone in one step. The history doubles as a log of how the knowledgebase grew.
