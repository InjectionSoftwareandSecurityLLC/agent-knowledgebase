---
name: accessible_interface
description: >
  Build or review web UI so it works with a keyboard and a screen reader:
  semantic HTML, labels, focus, dialogs, ARIA and WCAG 2.2 AA basics. Use
  whenever markup, a form, a menu, a modal or an interactive widget is written
  or reviewed.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/html_semantics_and_accessibility.md
  - ../../../../wiki/engineering/web/testing_front_ends.md
external: []
---

# Accessible Interface

**Use this when:** HTML, JSX or templates are written or reviewed. Scope: any web page or app. An existing design system's components win over hand-built ones.

## Rules
- **Right element first:** `button` for actions, `a href` for navigation, `label` for fields, `dialog` for modals. Never `div` or `span` with a click handler.
- **Page regions:** one `main`, plus `header`, `nav`, `footer`; headings `h1` to `h6` in order, chosen for structure, not size.
- **Every control has a name:** a `label` tied by `for`/`id` (or wrapping), never a placeholder alone. Icon-only buttons get a name from `aria-labelledby`, else `aria-label`.
- **Every `img` has `alt`:** a description if it informs, `alt=""` if decorative.
- **Buttons that only run script have `type="button"`;** inside a form the default is submit.
- **ARIA only to add what HTML can't** (`aria-expanded`, `aria-live`). A role is a promise of keyboard behaviour: no `role="button"` on a `div`.
- **Keyboard:** everything works with Tab, Enter and Space, in visual order. Never `outline: none` without a replacement focus style.
- **Skip link** as the first focusable element: `<a href="#main">Skip to content</a>`.
- **Modals** use `dialog.showModal()`; give a name with `aria-labelledby`, put `autofocus` on the element that should take focus first. Use `inert` to disable other regions.
- **WCAG 2.2 AA checks:** text contrast at least 4.5:1; pointer targets at least 24 by 24 CSS pixels (or spaced); focused control not hidden behind a sticky header.
- **Respect `prefers-reduced-motion: reduce`.**
- **Errors:** message text beside the field, linked to it, announced with `role="alert"`; keep the user's input.

## Steps
1. Write the markup with native elements and the rules above, before any CSS or script.
2. Tab through the page with the keyboard alone: every control reachable, order sensible, focus always visible.
3. Run an automated scan (`@axe-core/playwright` in a Playwright test); fix every reported violation.
4. Check the contrast of any new colour pair, and zoom the page to 200 percent.
5. Say in the report what was not checked (screen reader pass, real-user testing). An automated scan is not proof of accessibility.

## Decisions
- If a custom widget (tabs, combobox, menu) is needed → follow the matching pattern in the W3C ARIA Authoring Practices Guide, or use a tested library.
- If ARIA and native HTML disagree → native HTML wins; remove the ARIA.
- If unsure → grill the maintainer.
