---
name: front_end_testing
description: >
  Add tests to a front end: unit tests for logic, component tests with
  Testing Library, and Playwright end-to-end tests, plus an accessibility
  scan. Use when adding or fixing front-end behaviour, or when a front end
  has no tests.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/testing_front_ends.md
  - ../../../../wiki/engineering/web/html_semantics_and_accessibility.md
external: []
---

# Front-End Testing

**Use this when:** front-end behaviour is added, changed or fixed. Scope: browser front ends. A project's existing test runner wins.

## Rules
- **Logic goes in plain functions** and is unit tested there; no DOM needed.
- **Runner:** `node --test` for no-build projects; Vitest for Vite projects (`vitest run` in CI). Test files are named `*.test.*` next to the code.
- **Test what a user sees,** never class names, internal state or component instances.
- **Find elements by role and name first** (`getByRole('button', { name: ... })`), then label text, then text; a test id is the last resort.
- **A bug fix starts with a failing test** that reproduces it.
- **Cover the unhappy paths:** failed request, empty data, invalid input.
- **Mock only the network edge.** Keep everything inside the app real.
- **Component tests** run in jsdom or happy-dom for speed, or in Vitest Browser Mode with Playwright when layout, focus or real events matter.
- **End-to-end tests (Playwright):** a handful covering the journeys that must not break. Use locators and web-first assertions (`await expect(locator).toBeVisible()`); never fixed sleeps.
- **Each end-to-end test is independent:** its own data and storage; no order dependence.
- **Never test third-party sites or servers;** stub them.
- **Accessibility:** add an `@axe-core/playwright` scan to the main pages' tests. A clean scan is not a full accessibility review.
- **CI installs browsers:** `npx playwright install --with-deps`, then the test command. Keep `tsc --noEmit` in CI so tests are type-checked.

## Steps
1. Pick the level: pure logic → unit; one component's behaviour → component; a user journey → end-to-end.
2. Write the test first and watch it fail for the right reason.
3. Make it pass with the smallest change; refactor with the test green.
4. Run the whole suite, then a final run on a clean checkout (`npm ci`).
5. For a flaky test: find the missing wait or shared state; do not add retries to hide it.

## Decisions
- If a test needs many mocks → the unit is too large or too coupled; split it.
- If the project has no tests → add one end-to-end smoke test (loads, main action works) and a unit test per piece of logic touched; do not backfill everything.
- If a failure is visual only → check it by hand; do not assert on pixels unless the project already does.
- If unsure → grill the maintainer.
