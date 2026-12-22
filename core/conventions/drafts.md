---
sensitivity: public
---

# Drafts

Work should never be lost just because there wasn't time to finish it properly.

## Where drafts live

| Folder | Holds |
|---|---|
| `wiki/_drafts/` | Research findings and sources captured during work |
| `skills/_drafts/` | Incomplete but valuable skills or category work (rare) |

- Drafts use [templates/wiki_draft.md](../templates/wiki_draft.md) or the normal skill template.
- Drafts are **not** the real wiki or real skills. They follow no format beyond the template, and **routers and indexes never list them**, so a draft skill can't trigger by accident.
- If a topic comes up again and only a draft exists, **use the draft first**, before doing any new research.

## Capturing and asking

1. **During any task that involves research**, write the findings and their sources into a draft as you go.
2. **When the task is finished**, ask the maintainer whether to turn the drafts into finished articles or skills. If they say yes, do it in the proper [format](wiki_format.md). If not, the drafts stay.

## The review reminder

State lives in [`core/state.md`](../state.md). "Session" means a new conversation with an agent.

**At the start of each session:**

1. If both `_drafts/` folders are empty (apart from their README), do nothing.
2. If `snoozed_until` is set and today is earlier than it, do nothing.
3. If `last_draft_review` is **7 or more days ago**, ask: *"There are unreviewed drafts. Want to do a draft review first?"*
   - **Yes:** run the review ([write_wiki](../skills/write_wiki/SKILL.md)). Set `last_draft_review` to today, `declines` to 0, and clear `snoozed_until`.
   - **No:** add 1 to `declines`. If `declines` is now **more than 3**, set `snoozed_until` to today + 7 days and reset `declines` to 0.

The maintainer can **start a draft review at any time** by asking for one.
