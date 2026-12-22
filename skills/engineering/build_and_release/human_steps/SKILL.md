---
name: human_steps
description: >
  Guide a person through setup steps only they can do (dashboards, keys,
  account settings, a one-time migration) with a small script that takes them
  one step at a time. Use when a build or deploy needs a manual procedure.
sensitivity: public
wiki: []
external: []
---

# Steps Only a Person Can Do

**Use this when:** the procedure needs the maintainer's login, judgement or click. If an agent or script can do a step, let it.

## Rules
- **One focused task on screen at a time,** with how many are left.
- **Never invent a menu path.** If you don't know the current screen, check the docs or ask.
- **Secrets are typed into the script, never into the chat,** hidden as they're typed, and go straight to where they belong. They're never printed, logged or committed.
- Check that the file the secrets go into is ignored by git before writing to it.
- **Safe to run twice:** it updates a value rather than adding a second one.
- **Confirm before anything that can't be undone.**

## Steps
1. Read the project for what's needed: example environment files, the README, CI settings. List the steps in order, and for each value where it comes from, where it goes, and whether it's secret. Show the maintainer the list.
2. Write the exact route for each step: page to open, what to click, what to copy.
3. Write the script from [guide_template.sh](guide_template.sh), changing only the stages at the end: open the page, say what to do, take the value, save it, confirm, next. End with a summary that doesn't show secrets.
4. Check it without running it: syntax, every listed value captured, names matching what the project reads. Then give the maintainer the command to run.
5. Delete it when the job is done, unless the setup will be repeated. Then commit it and link it from the README.

## Decisions
- If there are only one or two steps → just write them out.
- If unsure → grill the maintainer.
