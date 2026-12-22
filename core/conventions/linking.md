---
sensitivity: public
---

# Linking

## Direct links only

- Links are **relative paths to the exact file**, e.g. `go/README.md` or `build_release/SKILL.md`, not to a bare folder. Relative links survive moving or copying the whole repository.
- An agent reaches anything by following links from a router or index. If finding something requires a search, an index is missing. Fix the index.

## Paired skills and articles

When a topic has both a skill and a wiki article ([why](skills_vs_wiki.md)), they **point at each other in their headers**:

- The skill's `wiki:` field lists the article.
- The article's `skills:` field lists the skill.

A skill's header is the **only** place it points to the wiki. Agents know to look there, so the body never repeats it.

## Cross-domain links

Links between domains are allowed, but they must be **declared** in the file's `external:` header field. Sharing one domain without another leaves those links pointing at nothing, and the declarations let the [share](../skills/share/SKILL.md) skill list them beforehand.

Each declaration records:

```yaml
external:
  - path: ../../../wiki/offensive_security/osint/README.md
    by: author            # "author" or the name of whoever made it
    summary: >
      1–3 sentences on what it's for, so someone without the file
      gets the idea and can build their own version.
```

- **`by`** tells a future reader whom to contact.
- **`summary`** means the link is still useful after the target is gone.

A link *within* the same domain needs no declaration.
