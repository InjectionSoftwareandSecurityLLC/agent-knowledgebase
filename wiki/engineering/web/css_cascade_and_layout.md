---
title: CSS Cascade and Layout
summary: How the cascade decides which rule wins, how to keep specificity under control, and when to reach for flexbox, grid, container queries and fluid sizing.
sensitivity: public
skills:
  - ../../../skills/engineering/web/layout_and_styling/SKILL.md
external: []
last_verified: 2026-12-11
---

# CSS Cascade and Layout

> **In short:** When several CSS rules set the same property, the cascade picks one by a fixed order: importance and origin, then cascade layer, then specificity, then source order. Most cases of CSS that seems not to apply are specificity or layer problems. For layout, use flexbox for a row or a column, grid for rows and columns together, and size things with units that respond to their container.

## How the cascade decides

The cascade is an algorithm that combines declarations from different sources and chooses one value per property.[^cascade] The order, from strongest to weakest, is:

1. **Origin and importance.** Declarations from the browser's own stylesheet, the user's, and yours are ranked separately, and `!important` reverses the normal order. Transitions beat everything; important declarations come next, in the reverse of the normal order.[^cascade]
2. **Cascade layer** (inside your own styles). The first-declared layer has the lowest priority and the last-declared the highest, and the order reverses for `!important`.[^layer]
3. **Specificity.** The selector with higher specificity wins.[^cascade]
4. **Order of appearance.** If everything else is equal, the later declaration wins.[^cascade]

One consequence surprises people: a lower-ranked origin or layer loses even if its selector is more specific.[^cascade] Specificity is only compared within the same origin and layer.

### Layers

`@layer` lets you decide ordering explicitly instead of fighting with selectors. Within author styles, normal declarations inside a layer have lower priority than normal declarations outside any layer.[^layer] So unlayered styles beat every layer, and a common arrangement is to put resets and third-party CSS in early layers, and leave your own rules unlayered or in later layers.

```css
@layer reset, base, components;

@layer reset {
  * { box-sizing: border-box; }
}
@layer components {
  .button { padding: 0.5rem 1rem; }
}
```

The first line fixes the order: `components` beats `base`, which beats `reset`, whatever the selectors say.[^layer]

### Specificity

Specificity is a weight built from the selector: one ID outranks any number of classes, attributes and pseudo-classes, and those outrank element names.[^specificity] `:is()` takes on the specificity of its most specific argument, while `:where()` always has zero specificity, which makes it the right wrapper for defaults you expect to be overridden.[^where] Inline styles outrank normal author styles, and only `!important` beats them.[^specificity] Keep selectors flat (one class), avoid IDs and `!important` in your own code, and when you must override something, put it in a later layer instead of stacking selectors.

## The box model

Every element is a box: content, padding, border, margin. With `box-sizing: border-box`, the `width` and `height` you set include content, padding and border, so a `350px` box with a `10px` border has `330px` of content width.[^boxsizing] It is the setting most stylesheets apply globally, since it makes widths add up.

## Flexbox and grid

Flexbox is a one-dimensional layout model that distributes space among items along a row or a column.[^flex] Grid is two-dimensional, laying out rows and columns together and suiting page areas as well as small components.[^grid]

| Use | When |
|---|---|
| Flexbox | A toolbar, a row of buttons, centring one thing, a list that wraps |
| Grid | A page skeleton, a card gallery, anything where rows and columns should line up |

`gap` sets the gutters between rows and columns, so you don't need margins on the children for spacing in a grid.[^gap] In a grid, `minmax()` gives a track a minimum size while letting it grow to fit content, which is how a gallery adapts without media queries.[^grid]

```css
.gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
  gap: 1rem;
}
```

## Responsive by container, not only by viewport

Media queries respond to the viewport. **Container queries** respond to the size of an ancestor, so a component can adapt wherever it is placed. You mark the ancestor with `container-type` (`inline-size` for width-based queries), then write `@container` rules.[^container]

```css
.post { container-type: inline-size; }

@container (min-width: 40rem) {
  .post-meta { display: flex; gap: 1rem; }
}
```

`clamp(min, preferred, max)` holds a value between two bounds, and is the usual way to get fluid type and spacing without a stack of breakpoints.[^clamp]

## Units that behave on phones

`vh` is the large-viewport unit (`lvh`). Browser interfaces such as address bars expand and retract on phones, so CSS also has small (`svh`), large (`lvh`) and dynamic (`dvh`) viewport units to match them.[^length] Use `svh` when something must fit on screen with the interface showing, and `dvh` when it should follow the interface as it changes.

## Custom properties

`--name: value` defines a custom property that you read with `var(--name)`. They are inherited down the tree, and are the standard way to hold colours, spacing and themes so that a change is made in one place.[^custom] Define them on `:root`, then override them on a subtree for a dark theme or a variant.

## Motion and preferences

Respect the user's operating-system setting. `@media (prefers-reduced-motion: reduce)` matches when the user has asked to minimise motion, and MDN notes that people with vestibular motion disorders may enable it.[^motion] Turn off or shorten large animations inside that query.

```css
@media (prefers-reduced-motion: reduce) {
  * { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}
```

## Traps that bite

- **Fighting specificity with `!important`.** Each `!important` forces the next one. Use a layer, or lower the competing selector with `:where()`.
- **`100vh` on mobile.** It is the large viewport; use `svh` or `dvh` instead.[^length]
- **Moving elements with `top`/`left` in animation.** Changing `top` and `left` causes layout shifts even on its own layer; animate `transform` instead.[^cls]
- **Images without dimensions.** Set `width` and `height` or `aspect-ratio` so the layout doesn't jump when they load.[^cls]
- **Styling by structure.** `div > div:nth-child(3)` breaks with the next markup change; style by class.

## References

[^cascade]: Mozilla contributors, *Introduction to the CSS cascade*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Cascade/Introduction (accessed 2026-12-11).
[^layer]: Mozilla contributors, *@layer*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@layer (accessed 2026-12-11).
[^specificity]: Mozilla contributors, *Specificity*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Cascade/Specificity (accessed 2026-12-11).
[^where]: Mozilla contributors, *:where()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Selectors/:where (accessed 2026-12-11).
[^boxsizing]: Mozilla contributors, *box-sizing*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/box-sizing (accessed 2026-12-11).
[^flex]: Mozilla contributors, *Basic concepts of flexbox*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Flexible_box_layout/Basic_concepts (accessed 2026-12-11).
[^grid]: Mozilla contributors, *Basic concepts of grid layout*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Grid_layout/Basic_concepts (accessed 2026-12-11).
[^gap]: Mozilla contributors, *gap*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/gap (accessed 2026-12-11).
[^container]: Mozilla contributors, *CSS container queries*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Containment/Container_queries (accessed 2026-12-11).
[^clamp]: Mozilla contributors, *clamp()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Values/clamp (accessed 2026-12-11).
[^length]: Mozilla contributors, *<length>*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Values/length (accessed 2026-12-11).
[^custom]: Mozilla contributors, *Using CSS custom properties (variables)*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Cascading_variables/Using_custom_properties (accessed 2026-12-11).
[^motion]: Mozilla contributors, *prefers-reduced-motion*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion (accessed 2026-12-11).
[^cls]: web.dev, *Optimize Cumulative Layout Shift*. https://web.dev/articles/optimize-cls (accessed 2026-12-11).
