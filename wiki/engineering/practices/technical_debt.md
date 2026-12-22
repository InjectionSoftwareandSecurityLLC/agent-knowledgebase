---
title: Technical Debt
summary: "The technical debt metaphor, the difference between prudent and reckless debt, how to decide what to pay down, and how to make debt visible without turning it into a blame list."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Technical Debt

> **In short:** Technical debt is a way to talk about the cost of shortcuts in a codebase: the extra effort every later change pays is the interest. Some debt is a sensible, deliberate trade for speed; some is a mess nobody chose. Pay down the debt in the code you change most, gradually, and keep a record of what you owe.

The phrase is easy to use and easy to abuse. It helps when it gives a team a shared way to weigh cleanup against features. It hurts when it becomes a label for any code someone dislikes.

## The metaphor

Martin Fowler describes technical debt as a metaphor coined by Ward Cunningham that frames cruft, the deficiencies in internal quality that make a system harder to modify and extend, as a financial debt. The extra effort it takes to add new features is the interest paid on the debt.[^debt]

His worked example makes it concrete. A confusing module structure means a feature that would take four days takes six; the two extra days are the interest. Cleaning up the structure might take five days, which is the principal. For one feature that is no gain, since nine days is worse than six. But if two more similar features are coming, removing the cruft first ends up faster.[^debt] The metaphor turns an argument about taste into a question about how much more change is coming in this area.

Fowler is careful about the limits of that arithmetic. Since there is no objective way to measure these costs, and estimates of them are not very accurate, he says the usual best route is to pay off the principal gradually, spending a little extra time removing cruft in the places you are already changing. That naturally focuses cleanup on the parts that change often, which are the parts where it matters most.[^debt]

## Prudent and reckless, deliberate and inadvertent

Not all debt is the same. Fowler's *Technical Debt Quadrant* separates two questions.[^quad]

| | Deliberate | Inadvertent |
|---|---|---|
| **Prudent** | Ship a known shortcut to make a release, with a plan to repay | Learn the better design only after the work is done |
| **Reckless** | Skip design because there seems to be no time | Take on debt through ignorance of good practice |

The first axis is prudent versus reckless. Prudent debt is a considered decision to adopt a design that is not sustainable in the longer term but gives a short-term benefit, such as making a release, with a plan to pay it back. A mess is reckless debt that brings crippling interest payments or a long period of paying down the principal.[^quad] The second axis is deliberate versus inadvertent: a team that knows it is taking on debt weighs the payoff, while a team ignorant of good practice takes on debt without realising how much.[^quad]

The fourth cell sounds odd, but Fowler argues prudent-inadvertent debt is inevitable even for excellent teams, because you learn while programming and may only understand the best design a year in.[^quad]

One more point from the same page: reckless debt need not be accidental. A team may know good design practice and still go quick and dirty because they think they cannot afford the time for clean code. Fowler agrees that this is usually reckless, because people underestimate where the "design payoff line" is: good design and clean code exist to make you go faster.[^quad]

The cell descriptions are my summary of the quadrant's axes. In practice, prudent debt with a plan is a loan you chose, and reckless debt is a drag you did not price in.

## What counts

Useful, concrete forms of debt include:

- code that is hard to change because of tangled responsibilities or missing tests;
- duplicated logic that must be edited in several places;
- outdated dependencies and runtimes;
- manual steps in the build or release that a script should do (see [Build Automation](../build_and_release/build_automation.md));
- missing documentation of a decision that people keep re-asking.

Things that are not debt, whatever people say: code in a style you dislike that works and rarely changes; a feature still unwritten; and a bug. Fowler makes the related point that the prudent debt to reach a release may not be worth paying down if the interest payments are small, such as in a rarely touched part of the code base.[^quad]

## Managing it

1. **Make it visible.** Keep a short list of known debts, each with where it is, what it costs now (for example, *adds a day to every change in billing*) and what fixing it would take. A vague "refactor everything" item cannot be scheduled.
2. **Price the interest, not the shame.** Record cost in time lost or incidents caused. The list is not a blame record.
3. **Pay at the point of change.** When a feature touches a messy area, leave it somewhat cleaner than you found it. That is the gradual approach above.
4. **Pay big debts with a plan.** If the fix is large, schedule it like any project, with a goal and a check for done. [Refactoring](refactoring.md) covers how to do it in small safe steps, and [Evolving Systems](../architecture/evolving_systems.md) covers replacing a large piece incrementally.
5. **Take on new debt on purpose.** If you choose a shortcut to hit a date, write down what it is and when you will fix it, so it is prudent rather than hidden.
6. **Do not over-pay.** Tidying code that will be deleted, or polishing something that never changes, is its own waste.

## Talking about it

The metaphor's main benefit is communication. Fowler notes it works well for talking to non-technical people about how to handle design problems.[^quad] Put the point in their terms: *the last three features in this area each took twice as long as planned; two more are planned; a week now would make those faster.* That is more persuasive than "the code is ugly".

Measurement pairs with this. A team that tracks change lead time and change fail rate (see [Estimation and Delivery](estimation_and_delivery.md)) can often see debt as rising lead time in specific services, and can check whether a cleanup helped.

## Traps

- **Calling everything debt.** If every irritation is debt, the word stops meaning anything and the list becomes unmanageable.
- **A "debt sprint" that never ends.** Large cleanup with no stated outcome tends to drift. Define what will be better and measure it.
- **Never paying.** Interest compounds: slow changes lead to rushed changes, which add more debt.
- **Paying for the wrong thing.** Cleaning the area nobody touches is wasted effort. Follow the change history.
- **Hiding it.** Deliberate debt that nobody recorded becomes inadvertent debt as soon as the author leaves.

## References

[^debt]: Martin Fowler, *Technical Debt*, 2019. https://martinfowler.com/bliki/TechnicalDebt.html (accessed 2026-12-11).
[^quad]: Martin Fowler, *Technical Debt Quadrant*, 2009. https://martinfowler.com/bliki/TechnicalDebtQuadrant.html (accessed 2026-12-11).
