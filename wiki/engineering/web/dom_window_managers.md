---
title: Window Managers in the DOM
summary: How a web page can behave like a desktop of overlapping windows (stacking, dragging, resizing, focus) and what changes on phones.
sensitivity: public
skills:
  - ../../../skills/engineering/web/desktop_os_site/SKILL.md
external: []
last_verified: 2026-12-06
---

# Window Managers in the DOM

> **In short:** Each window is a positioned element. A single rising `z-index` counter brings the focused window to the front, pointer events with pointer capture drive dragging and resizing, and a coarse-pointer media query switches phones to a full-screen app launcher. Stacking contexts are the main trap.

A desktop in the browser (a portfolio, a game shell, a nostalgic OS remake) needs the same few mechanics as a real window manager: an order of windows, a way to move them, and a way to know which one is active. The browser already provides each piece. This article explains how they fit and where they bite.

## Prior art

Several open projects show the pattern at different scales:

| Project | What it is | Notes |
|---|---|---|
| daedalOS | "Desktop environment in the browser" | React/Next.js static export; draggable, resizable windows with persisted size and position, taskbar, start menu, file explorer writing to IndexedDB. MIT licence.[^daedalos] |
| 98.js | A Windows 98 desktop remake in plain HTML, CSS and JavaScript | Its window code was spun off as the OS-GUI library.[^98js] |

A small site doesn't need a framework for this. A few hundred lines of vanilla JavaScript cover everything below.

## Stacking: who is in front

Windows overlap, so each one is absolutely (or fixed) positioned and given a `z-index`. The simplest focus model keeps one counter: whenever a window is focused, increment the counter and assign it to that window. The newest focus is always on top, and nothing ever needs re-sorting.

The trap is the **stacking context**. A `z-index` only competes with siblings in the same stacking context; a child's value "only [has] meaning within its parent's stacking context", and the parent is painted "as a single unit".[^stack] Many ordinary properties create a new stacking context: `position: fixed`, `opacity` below 1, any `transform` or `filter`, `will-change`, `isolation: isolate`, and others.[^stack] So:

- Keep all windows as **siblings in one container**, and raise the windows themselves, not something inside them.
- Watch for a `transform` (often added for an open/close animation) on an ancestor of the windows. It quietly creates a new context.
- Menus and tooltips that must appear above every window belong outside the window layer, or in the browser's top layer (popovers, modal dialogs).

## Dragging and resizing

**Pointer events** are "a single DOM event model to handle pointing input devices such as a mouse, pen/stylus or touch".[^pe] One set of handlers serves every device:

1. On `pointerdown` on the title bar (or a resize handle), record the pointer's offset from the window's corner and call `setPointerCapture(pointerId)`.
2. On `pointermove`, set the new position (or size) from the pointer minus the offset. Clamp it to the viewport, and enforce a minimum size for resizes.
3. On `pointerup` **and** `pointercancel`, end the drag.

**Pointer capture** makes the drag robust: after `setPointerCapture()`, "[s]ubsequent events for the pointer will be targeted at the capture element until capture is released", so the drag keeps working when the pointer outruns the title bar.[^capture]

Two details matter on touch screens:

- Set `touch-action: none` on drag handles. Otherwise the browser applies its own panning and zooming to the gesture.[^pe]
- Handle `pointercancel`. The browser fires it when it "decided to interpret the interaction as a pan/zoom instead", and the drag state must be cleared.[^pe]

**Cascading** the first position of new windows (a small offset for each window already open) keeps them from opening exactly on top of each other.

## Focus and accessibility

A window is close to a **non-modal dialog**: it has a title, controls, and content, and the rest of the page stays usable. The HTML `<dialog>` element supports this through `show()`. A dialog opened with `show()` is non-modal and doesn't close on Escape by default, while `showModal()` makes everything else inert.[^dialog]

Whether or not `<dialog>` is used, the ARIA guidance for dialogs applies to the pieces that matter: label each window with `aria-labelledby` pointing at its visible title; move focus into a window when it opens; return focus to the element that opened it when it closes; give close buttons an accessible name.[^apg] Keyboard users also need a way to switch windows, such as a taskbar of real buttons.

## Phones

A desktop of small overlapping windows doesn't survive a phone screen. The usual answer is a second presentation: a launcher grid of app icons, with each app opening full-screen.

The `pointer` media feature tells the two apart: `coarse` means "a pointing device of limited accuracy, such as a finger on a touchscreen", `fine` "an accurate pointing device, such as a mouse".[^pointer] Combining `(pointer: coarse)` with a width query, in CSS or through `window.matchMedia()` in script, picks the mode. Testing both is wiser than either alone, because tablets and touch laptops blur the line.

## Further reading

- MDN, *Stacking context*: the full list of properties that create one, with worked examples.
- W3C WAI-ARIA Authoring Practices, *Dialog (Modal) Pattern*: focus and keyboard rules that also inform non-modal windows.
- The daedalOS source: a complete, maintained example of a browser desktop.

## References

[^daedalos]: Dustin Brett, *daedalOS*, GitHub. https://github.com/DustinBrett/daedalOS (accessed 2026-12-06).
[^98js]: Isaiah Odhner, *98.js*, GitHub. https://github.com/1j01/98 (accessed 2026-12-06).
[^stack]: MDN Web Docs, *Stacking context*. https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_positioned_layout/Stacking_context (accessed 2026-12-06).
[^pe]: MDN Web Docs, *Pointer events*. https://developer.mozilla.org/en-US/docs/Web/API/Pointer_events (accessed 2026-12-06).
[^capture]: MDN Web Docs, *Element: setPointerCapture() method*, last modified 2025-10-01. https://developer.mozilla.org/en-US/docs/Web/API/Element/setPointerCapture (accessed 2026-12-06).
[^dialog]: MDN Web Docs, *&lt;dialog&gt;: The Dialog element*. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog (accessed 2026-12-06).
[^apg]: W3C Web Accessibility Initiative, *Dialog (Modal) Pattern*, ARIA Authoring Practices Guide. https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/ (accessed 2026-12-06).
[^pointer]: MDN Web Docs, *pointer* (CSS media feature). https://developer.mozilla.org/en-US/docs/Web/CSS/@media/pointer (accessed 2026-12-06).
