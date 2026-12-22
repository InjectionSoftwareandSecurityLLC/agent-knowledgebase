---
sensitivity: public
---

# Glossary and Decision Templates

For [shared_language](SKILL.md). Create each file when there's something to put in it.

## `GLOSSARY.md`

```markdown
# <Project>

<One or two sentences: what this is.>

## Terms

**Order**: what a **Customer** has asked to buy, from checkout until delivery.
_Avoid_: purchase, transaction

**Customer**: a person or organisation that places an **Order**.
_Avoid_: client, buyer, account
```

Bold a term wherever another definition uses it, so the links between ideas show. Group terms under headings once there are natural clusters.

**A project with separate areas** gets a `GLOSSARY_MAP.md` at the root. It lists each area, where its own glossary is, and how the areas relate ("Ordering → Billing: Ordering announces a shipment; Billing turns it into an invoice").

## `docs/decisions/0001_<name>.md`

```markdown
# <The decision, as a short title>

<One to three sentences: the situation, what we chose, and why.>
```

Add *Options considered* or *Consequences* only when they'd surprise someone.

**Usually worth recording:** the overall shape of the system; how its parts talk; a technology that would take months to replace; who owns which data; doing something the unusual way on purpose; a limit the code doesn't show (a contract, a law, a speed target); an option that was turned down and will be suggested again.
