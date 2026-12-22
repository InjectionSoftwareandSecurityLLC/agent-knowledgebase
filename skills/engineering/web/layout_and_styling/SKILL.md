---
name: layout_and_styling
description: >
  Write CSS that stays predictable: cascade layers, low specificity, flexbox
  and grid layout, container queries, fluid sizing, custom properties and
  mobile viewport units. Use whenever CSS is written, restyled or debugged.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/css_cascade_and_layout.md
  - ../../../../wiki/engineering/web/web_performance.md
external: []
---

# Layout and Styling

**Use this when:** CSS is written, changed or debugged. Scope: any site. A CSS framework already in the project (for example Bootstrap) keeps its conventions; add your own rules in a later layer or file, not by editing its files.

## Rules
- **Global reset first:** `*, *::before, *::after { box-sizing: border-box; }`.
- **Order the cascade with `@layer`:** declare the order on the first line (`@layer reset, base, components, utilities;`). Third-party CSS goes in an early layer; unlayered styles beat every layer.
- **Keep specificity flat:** one class per rule. No IDs in selectors. No `!important` in your own CSS, except the reduced-motion reset below.
- **Defaults that must be overridable** are wrapped in `:where()` (zero specificity).
- **Layout:** flexbox for a row or a column; grid for rows and columns together. Space items with `gap`, not margins on the children.
- **Responsive galleries:** `grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr))` before any media query.
- **Components adapt to their container:** `container-type: inline-size` on the wrapper and `@container (min-width: ...)` rules, not viewport media queries.
- **Fluid type and spacing:** `clamp(min, preferred, max)`; sizes in `rem`.
- **Mobile height:** never `100vh` for full-screen sections. Use `100svh` (fits with browser bars showing) or `100dvh` (follows them).
- **Tokens live in custom properties** on `:root` (`--color-bg`, `--space-2`); a theme overrides them on a subtree.
- **Animate `transform` and `opacity` only;** never `top` or `left`.
- **Images:** set `width` and `height` or `aspect-ratio` so layout does not jump.
- **Always include:**
  ```css
  @media (prefers-reduced-motion: reduce) {
    * { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
  }
  ```
- **Style by class,** never by DOM structure (`div > div:nth-child(3)`).

## Steps
1. Open the existing stylesheet and find its layers, tokens and naming. Follow them.
2. Write the new rules in the right layer with one-class selectors.
3. Test at 320, 768 and 1280 pixels wide, and with text zoomed to 200 percent.
4. When a rule does not apply, open DevTools' Styles pane and see which declaration won, and why (layer, specificity, order), before adding anything.

## Decisions
- If a rule needs `!important` to win → move the competing rule to an earlier layer, or lower its specificity with `:where()`.
- If a design needs a fixed breakpoint → use a container query if the component can sit in different places; otherwise a media query.
- If a CSS-in-JS or utility framework is already used → follow it; do not mix approaches in one component.
- If unsure → grill the maintainer.
