---
title: Refactoring
summary: "Restructuring code without changing what it does: the definition, how to do it in small safe steps behind tests, when to do it, and when not to."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/write_tests_for_legacy_code/SKILL.md
external: []
last_verified: 2026-12-11
---

# Refactoring

> **In short:** A refactoring changes how code is built, not what it does. Do it in small steps, run the tests after each, and never mix it with a behaviour change in the same commit. Without tests, first pin the current behaviour, then restructure.

Fowler's definition is the one most people use. As a noun, a refactoring is "a change made to the internal structure of software to make it easier to understand and cheaper to modify without changing its observable behavior". As a verb, it means restructuring by applying a series of such changes.[^def] Two parts carry the weight. The goal is easier understanding and cheaper change, and the constraint is that observable behaviour stays the same. A change that fixes a bug or adds a feature is not a refactoring, even if it also tidies up.

The refactoring.com catalogue describes the heart of the practice as a series of small, behaviour-preserving transformations, each doing little, so that the sum of many is large but the risk of each is tiny.[^cat]

## Why it pays

Technical debt, the subject of [Technical Debt](technical_debt.md), is cruft that makes every later change slower. Refactoring is how that debt is paid down. Fowler's usual advice is to pay it gradually, spending a little extra effort cleaning the areas you are already changing, so the effort lands where change is frequent.[^debt]

## The loop

1. Make sure a test covers the behaviour you are about to touch. If none does, write one that records what the code does now, even if the behaviour is odd; see [Writing Tests for Legacy Code](../../../skills/engineering/practices/write_tests_for_legacy_code/SKILL.md).
2. Make one small structural change: rename, extract a function, inline a variable, move a method.
3. Run the tests. If they fail, undo the step instead of debugging it; the step was small, so redoing it differently is cheap.
4. Commit. Small, working commits make the change easy to review and to bisect.
5. Repeat, and stop when the code is clear enough for the change you came to make.

One rule keeps this safe: while refactoring, do not change behaviour, and while changing behaviour, do not restructure. Mixed commits make review harder, and when a bug appears you cannot tell which kind of change caused it.

## A worked example

This Go function works, but the discount rules are buried in nested conditions. The refactoring extracts the rule into a named function and flattens the branches. A check that runs both versions over many inputs confirms the observable behaviour is the same.

<!-- check: run -->
```go
package main

import "fmt"

// before: rules buried in nesting
func priceBefore(qty int, member bool) int {
	total := qty * 100
	if qty >= 10 {
		if member {
			total = total - total*15/100
		} else {
			total = total - total*10/100
		}
	} else {
		if member {
			total = total - total*5/100
		}
	}
	return total
}

// after: the rule has a name, and the shape is flat
func discountPercent(qty int, member bool) int {
	switch {
	case qty >= 10 && member:
		return 15
	case qty >= 10:
		return 10
	case member:
		return 5
	default:
		return 0
	}
}

func priceAfter(qty int, member bool) int {
	total := qty * 100
	return total - total*discountPercent(qty, member)/100
}

func main() {
	same := true
	for qty := 0; qty <= 50; qty++ {
		for _, member := range []bool{false, true} {
			if priceBefore(qty, member) != priceAfter(qty, member) {
				same = false
			}
		}
	}
	fmt.Println("behaviour unchanged:", same)
}
```

<!-- check: output -->
```text
behaviour unchanged: true
```

In real work the comparison lives in a test, and you delete the old version once the new one is trusted.

## What to look for

Fowler's term for a hint that a refactoring may help is a *code smell*: a surface sign that usually points to a deeper problem.[^smell] Common smells are long functions, duplicated logic, a function that needs many parameters, one type that knows too much about another, and names that no longer say what the code does. A smell is a prompt to look, not a verdict.

## When not to

- **No safety net and no time to build one.** Pin the behaviour first, or leave it alone.
- **Code that is about to be deleted or replaced.** Tidying it is wasted effort.
- **Code you never touch and that works.** The debt is real but the interest is zero, which is the reasoning Fowler gives for leaving prudent debt in rarely changed areas.[^quad]
- **A large rewrite dressed as a refactor.** If the step cannot be done in minutes with tests green, it is a project. Plan it as one, and see [Evolving Systems](../architecture/evolving_systems.md) for incremental replacement.
- **Speculative generality.** Adding flexibility for needs that may never come is its own cost. Fowler's *Yagni* ("you aren't gonna need it") page argues against building capability for presumed future requirements.[^yagni]

## Tools

Editors and language servers can rename and extract across a whole project, which is more reliable than search and replace. Prefer them when they exist, and commit a mechanical change on its own so a reviewer can skim it.

## References

[^def]: Martin Fowler, *Definition Of Refactoring*, 2004. https://martinfowler.com/bliki/DefinitionOfRefactoring.html (accessed 2026-12-11).
[^cat]: Martin Fowler, *Refactoring Catalog*. https://refactoring.com/ (accessed 2026-12-11).
[^debt]: Martin Fowler, *Technical Debt*, 2019. https://martinfowler.com/bliki/TechnicalDebt.html (accessed 2026-12-11).
[^smell]: Martin Fowler, *Code Smell*. https://martinfowler.com/bliki/CodeSmell.html (accessed 2026-12-11).
[^quad]: Martin Fowler, *Technical Debt Quadrant*, 2009. https://martinfowler.com/bliki/TechnicalDebtQuadrant.html (accessed 2026-12-11).
[^yagni]: Martin Fowler, *Yagni*. https://martinfowler.com/bliki/Yagni.html (accessed 2026-12-11).
