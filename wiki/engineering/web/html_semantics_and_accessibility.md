---
title: HTML Semantics and Accessibility
summary: Why the right HTML element gives you keyboard, screen reader and form behaviour for free, when ARIA helps and when it hurts, and the WCAG 2.2 rules that are easy to check.
sensitivity: public
skills:
  - ../../../skills/engineering/web/accessible_interface/SKILL.md
  - ../../../skills/engineering/web/front_end_testing/SKILL.md
external: []
last_verified: 2026-12-11
---

# HTML Semantics and Accessibility

> **In short:** Use the element that means what you are building: `button` for actions, `a` for navigation, `label` for form fields, `dialog` for dialogs, `main`/`nav`/`header` for page regions. Browsers and assistive technology already know what these do. ARIA is a patch for the cases HTML can't cover, and wrong ARIA is worse than none.

## Why semantics matter

The accessible-HTML guidance at MDN is blunt: use the right element for the right job, because the browser provides so many built-in accessibility hooks.[^mdna11y] A `<button>` is styled, focusable, and activated with Tab, Space and Enter without any code. A `<div>` with a click handler has none of that, and you would have to rebuild each part.[^mdna11y]

Semantic structure also gives screen reader users a map of the page. Elements such as `<nav>`, `<main>`, `<footer>` and `<article>` give tools clues about the content they are navigating.[^mdna11y]

| You want | Use | Not |
|---|---|---|
| Do something on this page | `<button type="button">` | `<div onclick>` |
| Go somewhere | `<a href>` | `<span onclick>` or a button with `location.href` |
| Name a form control | `<label for="id">` or a wrapping `<label>` | Placeholder text alone |
| A modal | `<dialog>` with `showModal()` | A positioned `<div>` you manage by hand |
| Page regions | `<header>`, `<nav>`, `<main>`, `<footer>` | A pile of `<div class="nav">` |
| Headings | `<h1>` to `<h6>` in order | Bold text sized with CSS |

## Forms

A `<label>` is tied to its control programmatically, so a screen reader reads the label when the control is focused, and clicking the label focuses the control.[^label] Link them with `for` and the control's `id`, or wrap the control in the label. A placeholder disappears as soon as someone types and is not a substitute.

A `<button>` inside a form submits it unless its `type` says otherwise, so set `type="button"` for buttons that only run script.[^button]

## Images and text alternatives

Give every informative `<img>` an `alt` that says what it conveys. An empty `alt=""` marks the image as decoration, which tells non-visual browsers they may skip it.[^img] MDN advises a useful `alt` value whenever possible, since the text also replaces the image when it fails to load.[^img] Icon-only buttons need a name too, from visible text, from `aria-labelledby`, or as a last resort from `aria-label`.[^arialabel]

## Dialogs and focus

A `<dialog>` opened with `showModal()` is modal: the rest of the page becomes inert, and the browser closes it on Escape through a `cancel` event.[^dialog] MDN recommends `show()` or `showModal()` over setting the `open` attribute, because a dialog opened with the attribute is non-modal.[^dialog] When `showModal()` opens it, focus goes to the first nested focusable element, and you can choose a better starting point with `autofocus`.[^dialog] The `inert` attribute does the same for any region you choose: inert content can't be clicked or focused and is hidden from assistive technology.[^inert]

<!-- check: skip: HTML fragment, not runnable -->
```html
<button type="button" id="open">Edit profile</button>

<dialog id="profile" aria-labelledby="profile-title">
  <h2 id="profile-title">Edit profile</h2>
  <form method="dialog">
    <label for="name">Name</label>
    <input id="name" name="name" autocomplete="name" required>
    <button value="cancel">Cancel</button>
    <button value="save">Save</button>
  </form>
</dialog>

<script type="module">
  const dialog = document.getElementById("profile");
  document.getElementById("open").addEventListener("click", () => dialog.showModal());
</script>
```

A form with `method="dialog"` closes the dialog on submit and puts the clicked button's `value` in `dialog.returnValue`.[^dialog]

## ARIA: when and how

ARIA adds roles, states and properties that tell assistive technology what an element is. The W3C's ARIA guide opens with the warning that no ARIA is better than bad ARIA, and gives two principles.[^apg]

1. **A role is a promise.** `<div role="button">` promises that you also wrote the keyboard behaviour. ARIA roles do not add keyboard behaviour or styling the way real HTML elements do.[^apg]
2. **ARIA can cloak.** `aria-label` on a link replaces what assistive technology reads, so the visible link text is no longer announced.[^apg]

The rule that follows is to reach for native HTML first, and use ARIA only to express what HTML can't, such as `aria-expanded` on a disclosure button or `aria-live` on a status message. When visible text already names an element, use `aria-labelledby` rather than `aria-label`.[^arialabel]

## Keyboard and focus

WCAG requires that all functionality be operable through a keyboard interface, and that any keyboard-operable interface has a mode where the focus indicator is visible.[^wcag] Native elements do the first part for you. So never remove the focus outline without replacing it with something at least as visible. A **skip link**, an `<a href="#main">` placed as close as possible to the opening `<body>` and aimed at the main content, lets keyboard users bypass the repeated header and navigation.[^mdna11y]

## WCAG 2.2 rules you can check

WCAG 2.2 is a W3C Recommendation, first published on 5 October 2023; the current text is dated 12 December 2024.[^wcag] The criteria that most often fail and are simple to test:

| Criterion | Requirement |
|---|---|
| 1.4.3 Contrast (Minimum), AA | Text has a contrast ratio of at least 4.5:1, with exceptions such as large text[^wcag] |
| 2.5.8 Target Size (Minimum), AA | Pointer targets are at least 24 by 24 CSS pixels, with exceptions for spacing and equivalents[^new22] |
| 2.4.11 Focus Not Obscured (Minimum), AA | A focused control is not entirely hidden by other content, such as a sticky header[^new22] |
| 4.1.2 Name, Role, Value | Every control exposes a name and role to assistive technology[^wcag] |

WCAG 2.2 removed 4.1.1 Parsing as obsolete.[^new22] Automated checkers find only some of these problems. Playwright's accessibility guide says automated tests detect some common problems and that many can only be found by manual testing, so combine automated scans, manual checks and testing with real users.[^pwa11y] See [testing front ends](testing_front_ends.md).

## Traps that bite

- **Clickable `div`s and `span`s.** They are unreachable by keyboard and unlabelled for screen readers.
- **`outline: none` with nothing in its place.** Keyboard users lose track of focus, and the focus indicator is a WCAG requirement.[^wcag]
- **Using headings for size.** Choose the level for structure, then style it with CSS.
- **Icon buttons with no name.** A button containing only an SVG has no accessible name until you give it one.[^arialabel]
- **Dialogs that don't trap or return focus.** Prefer `<dialog>` and `showModal()` over custom ones.
- **Text over images or gradients without a contrast check.**

## References

[^mdna11y]: Mozilla contributors, *HTML: A good basis for accessibility*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Accessibility/HTML (accessed 2026-12-11).
[^label]: Mozilla contributors, *<label>*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/label (accessed 2026-12-11).
[^button]: Mozilla contributors, *<button>*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/button (accessed 2026-12-11).
[^img]: Mozilla contributors, *<img>*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/img (accessed 2026-12-11).
[^arialabel]: Mozilla contributors, *ARIA: aria-label attribute*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Attributes/aria-label (accessed 2026-12-11).
[^dialog]: Mozilla contributors, *<dialog>*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog (accessed 2026-12-11).
[^inert]: Mozilla contributors, *inert*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Global_attributes/inert (accessed 2026-12-11).
[^apg]: W3C Web Accessibility Initiative, *Read Me First*, ARIA Authoring Practices Guide. https://www.w3.org/WAI/ARIA/apg/practices/read-me-first/ (accessed 2026-12-11).
[^wcag]: W3C, *Web Content Accessibility Guidelines (WCAG) 2.2*, 2024. https://www.w3.org/TR/WCAG22/ (accessed 2026-12-11).
[^new22]: W3C Web Accessibility Initiative, *What's New in WCAG 2.2*. https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/ (accessed 2026-12-11).
[^pwa11y]: Microsoft, *Accessibility testing*, Playwright documentation. https://playwright.dev/docs/accessibility-testing (accessed 2026-12-11).
