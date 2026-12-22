---
title: Testing Front Ends
summary: What to test at each level of a front end, how to write tests that survive refactors, and the tools (node:test, Vitest, Testing Library, Playwright) and their roles.
sensitivity: public
skills:
  - ../../../skills/engineering/web/front_end_testing/SKILL.md
  - ../../../skills/engineering/web/accessible_interface/SKILL.md
external: []
last_verified: 2026-12-11
---

# Testing Front Ends

> **In short:** Test behaviour a user can see, not how the code is built. Put logic in plain functions and test those fast. Test components by rendering them and using them the way a person would (find a button by its role and name, click it, read the result). Keep a few end-to-end tests in a real browser for the journeys that must never break. Tests that check class names or internal state fail for the wrong reasons.

## Three levels

| Level | Checks | Tool examples | Speed |
|---|---|---|---|
| Unit | A function: price maths, parsing, formatting | `node:test`, Vitest | Milliseconds |
| Component | A rendered component, with events | Vitest with Testing Library, in a simulated or real browser | Fast |
| End to end | The whole app in a real browser, through the network | Playwright | Slowest |

The rule of thumb that follows is a judgement, not a measured law: more tests at the bottom, fewer at the top, and move logic down whenever you can. A function that computes a cart total needs no browser to test.

## Unit tests

Node ships a test runner in the `node:test` module, marked stable, with `test`, `describe` and assertions from `node:assert`.[^nodetest] Vitest is a runner built on Vite that fits projects already using it, and requires Vite 6.4 or newer and Node 22.12 or newer.[^vitest] Both run files directly, with no browser.

<!-- check: run -->
```js
import { test } from "node:test";
import assert from "node:assert/strict";

// The logic under test: pure, no DOM.
export function cartTotal(items, { discountPercent = 0 } = {}) {
  const cents = items.reduce((sum, { priceCents, qty }) => sum + priceCents * qty, 0);
  return Math.round(cents * (1 - discountPercent / 100));
}

test("totals quantity times price", () => {
  assert.equal(cartTotal([{ priceCents: 250, qty: 2 }, { priceCents: 100, qty: 1 }]), 600);
});

test("applies a percentage discount", () => {
  assert.equal(cartTotal([{ priceCents: 1000, qty: 1 }], { discountPercent: 15 }), 850);
});

test("an empty cart is zero, not NaN", () => {
  assert.equal(cartTotal([]), 0);
});
```

Run with `node --test`, or `vitest run` once to execute without watching for changes.[^vitest]

## Component tests

Testing Library's guiding principle is that the more your tests resemble the way the software is used, the more confidence they give.[^tl] In practice:

- Find elements as a user or assistive technology would: by role and accessible name, then by label text, and only as a last resort by a test id.[^tlqueries] If you can't find the button by its role, a screen reader user probably can't either, which makes the test a free accessibility check.
- Deal with rendered DOM nodes, not component instances or internal state.[^tl]
- Assert on what is visible: text, a disabled button, an alert.

A component test needs a DOM. Vitest's `environment` option picks between `node` (the default), `jsdom` and `happy-dom`, which simulate one in Node.[^vitestenv] Vitest also has **Browser Mode**, which runs tests in a real browser, giving access to `window` and `document`; it recommends Playwright as the provider because it supports parallel execution.[^vitestbrowser] A simulated DOM is faster to start and a real browser is more faithful (layout, focus, real events), so use the real browser for anything that depends on those.

## End-to-end tests

Playwright drives real browsers. Install with `npm init playwright@latest`, and in CI use `npx playwright install --with-deps` to get the browsers and their system dependencies.[^pwintro][^pwci]

The documented best practices read like a checklist:[^pwbest]

- **Test user-visible behaviour**, not function names, array types or CSS classes.
- **Use locators.** `getByRole`, `getByText` and similar are the recommended built-ins, and they auto-wait and retry.[^pwlocators] Before acting, Playwright checks that the element is visible, stable (not animating) and receives events (not covered by something else).[^pwaction]
- **Use web-first assertions** such as `await expect(locator).toBeVisible()`. They retry until the condition holds or the timeout (5 seconds by default) is reached, which replaces sleeps.[^pwassert]
- **Isolate tests.** Each test should run independently with its own storage, cookies and data.
- **Don't test what you don't control.** Links to external sites and third-party servers make tests slow and flaky.
- **Lint and type-check the tests**, including a rule against missing `await`.

```ts
import { test, expect } from "@playwright/test";

test("a visitor can sign up", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert")).toHaveText(/check your inbox/i);
});
```

## Accessibility checks

Playwright's guide shows scanning a page with the axe engine through `@axe-core/playwright`, and says plainly that automated tests find only some problems, so also do manual assessments and testing with people.[^pwa11y] Treat a clean scan as meaning only that nothing was detected automatically, never as proof that the page is accessible. See [HTML semantics and accessibility](html_semantics_and_accessibility.md).

## What not to test

- Library behaviour (that React renders a list).
- Styling, except where behaviour depends on it (a hidden element).
- Implementation details that a refactor would change.

## Traps that bite

- **Selecting by CSS class or structure.** Any restyle breaks it.[^pwbest]
- **Fixed `sleep`s.** Wait for a condition: auto-waiting locators and web-first assertions do.[^pwassert]
- **Shared state between tests.** One test's leftovers change the next.[^pwbest]
- **Testing only the happy path.** Cover the failed request, the empty list and the invalid form.
- **Mocking everything.** A test where every collaborator is a mock proves only that the mocks agree with each other. Mock the network edge, keep the rest real.

## References

[^nodetest]: OpenJS Foundation, *Node.js Documentation: Test runner*, v26.15.0. https://nodejs.org/api/test.html (accessed 2026-12-11).
[^vitest]: Vitest contributors, *Getting Started*, Vitest documentation. https://vitest.dev/guide/ (accessed 2026-12-11).
[^tl]: Testing Library contributors, *Guiding Principles*. https://testing-library.com/docs/guiding-principles/ (accessed 2026-12-11).
[^tlqueries]: Testing Library contributors, *About Queries*. https://testing-library.com/docs/queries/about/ (accessed 2026-12-11).
[^vitestenv]: Vitest contributors, *environment*, Vitest configuration. https://vitest.dev/config/environment (accessed 2026-12-11).
[^vitestbrowser]: Vitest contributors, *Browser Mode*, Vitest documentation. https://vitest.dev/guide/browser/ (accessed 2026-12-11).
[^pwintro]: Microsoft, *Installation*, Playwright documentation. https://playwright.dev/docs/intro (accessed 2026-12-11).
[^pwci]: Microsoft, *Continuous Integration*, Playwright documentation. https://playwright.dev/docs/ci (accessed 2026-12-11).
[^pwbest]: Microsoft, *Best Practices*, Playwright documentation. https://playwright.dev/docs/best-practices (accessed 2026-12-11).
[^pwlocators]: Microsoft, *Locators*, Playwright documentation. https://playwright.dev/docs/locators (accessed 2026-12-11).
[^pwaction]: Microsoft, *Auto-waiting*, Playwright documentation. https://playwright.dev/docs/actionability (accessed 2026-12-11).
[^pwassert]: Microsoft, *Assertions*, Playwright documentation. https://playwright.dev/docs/test-assertions (accessed 2026-12-11).
[^pwa11y]: Microsoft, *Accessibility testing*, Playwright documentation. https://playwright.dev/docs/accessibility-testing (accessed 2026-12-11).
