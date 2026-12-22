---
title: JavaScript Language Essentials
summary: "The parts of JavaScript that cause most surprises: equality, scope and closures, this, defaults, copying, and the modern habits that replace old ones."
sensitivity: public
skills:
  - ../../../skills/engineering/web/vanilla_js_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# JavaScript Language Essentials

> **In short:** Most JavaScript bugs come from a handful of rules: `==` converts types, `var` is function-scoped, `this` depends on how a function is called, `||` treats `0` and `""` as missing, and `const` doesn't freeze a value. Use `===`, `const` and `let`, `??`, and `structuredClone`, and you avoid nearly all of them.

## Equality

JavaScript has three comparisons. `==` converts types before comparing. `===` compares without converting.[^equality] `Object.is` differs from `===` only in how it treats signed zeros and `NaN`.[^objectis] `NaN === NaN` is `false`, so test for it with `Object.is(x, NaN)`.

Use `===` by default. The one common deliberate use of `==` is `value == null`, which is true for both `null` and `undefined`.

## Scope and declarations

`let` and `const` are scoped to the enclosing block, can't be redeclared in the same scope, and can't be used before the line that declares them (the temporal dead zone).[^let] `var` is function-scoped, which is why old code is full of workarounds. Write `const` unless the variable must be reassigned, then `let`.

`const` stops reassignment of the name, not changes to the value. If the constant holds an object, its properties can still be added, updated or removed.[^const]

## Closures

A closure is a function together with references to the variables around it, and every function gets one when it is created.[^closure] The practical trap is the loop variable: with `var` there is one variable for the whole loop, so every callback sees its final value. With `let` each iteration gets its own.

## `this`

The value of `this` depends on how a function is called, not where it is written. As a method (`obj.method()`) it is `obj`. Called alone, it is `undefined` in strict mode and the global object otherwise. Arrow functions are the exception: they don't create their own `this` and keep the one from the enclosing code.[^this] ES modules are strict mode automatically.[^modules]

That is why a method pulled off its object and passed around (`const f = obj.method; f()`) loses its `this`, and why callbacks that need the surrounding `this` are written as arrow functions.

## Defaults and missing values

`a || b` returns `b` whenever `a` is any falsy value, including `0`, `""` and `false`. `a ?? b` returns `b` only when `a` is `null` or `undefined`.[^nullish] For defaults, `??` is almost always what you meant. Optional chaining (`a?.b`) returns `undefined` instead of throwing when `a` is `null` or `undefined`.[^optional]

## Copying and changing data

Object spread (`{ ...obj }`) and array spread copy one level, so nested objects stay shared. `structuredClone` makes a deep copy using the structured clone algorithm, and throws `DataCloneError` if any part can't be cloned.[^clone] Function objects can't be cloned, and neither can DOM nodes.[^cloneinfo]

Several array methods have a copying twin that returns a new array and leaves the original alone. `toSorted` is the copying version of `sort`, available in all major browsers since July 2023.[^tosorted] `sort` itself changes the array in place, and its default order compares elements as strings.[^sort] Prefer the copying forms for data you share.

<!-- check: run -->
```js
// Equality and coercion
console.log(0 == "", 0 === "", null == undefined, null === undefined);
console.log(NaN === NaN, Object.is(NaN, NaN));

// || versus ??
const options = { retries: 0, label: "" };
console.log(options.retries || 3, options.retries ?? 3);
console.log(options.label || "none", options.label ?? "none");
console.log(options.missing?.deep?.value);

// Closures capture variables, not values
const withVar = [];
for (var i = 0; i < 3; i++) withVar.push(() => i);
console.log(withVar.map((f) => f()));
const withLet = [];
for (let j = 0; j < 3; j++) withLet.push(() => j);
console.log(withLet.map((f) => f()));

// const does not freeze; toSorted copies
const list = [3, 1, 2];
list.push(0);
const sorted = list.toSorted((a, b) => a - b);
console.log(list, sorted);

// Shallow and deep copies
const original = { when: new Date(0), tags: ["a"] };
const shallow = { ...original };
const deep = structuredClone(original);
original.tags.push("b");
console.log(shallow.tags, deep.tags, deep.when instanceof Date);

// this is decided by the call
const counter = { n: 0, read() { return this?.n; } };
const detached = counter.read;
console.log(counter.read(), detached());
```

<!-- check: output -->
```text
true false true false
false true
3 0
none 
undefined
[ 3, 3, 3 ]
[ 0, 1, 2 ]
[ 3, 1, 2, 0 ] [ 0, 1, 2, 3 ]
[ 'a', 'b' ] [ 'a' ] true
0 undefined
```

## Functions and iteration

Functions are values: pass them, return them, store them. Prefer small functions and array methods (`map`, `filter`, `find`, `reduce`, `some`) over index loops when transforming data, and `for...of` when you need to stop early or `await` inside the loop. `map` builds a new array, so calling it without using the result is an anti-pattern; use `forEach` or `for...of` for side effects.[^map]

## Modules

Code in a module is strict, has its own scope, and shares only what it exports.[^modules] The [modules and build tools article](modules_bundlers_and_build_tools.md) covers loading them. Asynchronous code, promises and `await` are in [the event loop article](event_loop_and_async_javascript.md).

## Traps that bite

- **Sorting numbers as text.** `[10, 9, 1].sort()` compares as strings unless you pass a comparator, as the sample does.[^sort]
- **`typeof null`** is `"object"`, so test `value === null` explicitly.[^typeof]
- **Mutating a shared array or object** while another part of the program reads it. Copy first.

## Perspectives

Whether to write `class` or plain functions and objects is a matter of taste in JavaScript, since both are first-class. The React team recommends function components rather than classes for new code, though class components are still supported.[^react-class] Outside React the choice is yours; pick one style per project.

## References

[^equality]: Mozilla contributors, *Equality comparisons and sameness*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Equality_comparisons_and_sameness (accessed 2026-12-11).
[^let]: Mozilla contributors, *let*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/let (accessed 2026-12-11).
[^const]: Mozilla contributors, *const*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/const (accessed 2026-12-11).
[^closure]: Mozilla contributors, *Closures*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Closures (accessed 2026-12-11).
[^this]: Mozilla contributors, *this*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/this (accessed 2026-12-11).
[^modules]: Mozilla contributors, *JavaScript modules*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules (accessed 2026-12-11).
[^nullish]: Mozilla contributors, *Nullish coalescing operator (??)*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Nullish_coalescing (accessed 2026-12-11).
[^optional]: Mozilla contributors, *Optional chaining (?.)*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Optional_chaining (accessed 2026-12-11).
[^cloneinfo]: Mozilla contributors, *The structured clone algorithm*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Web_Workers_API/Structured_clone_algorithm (accessed 2026-12-11).
[^objectis]: Mozilla contributors, *Object.is()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Object/is (accessed 2026-12-11).
[^sort]: Mozilla contributors, *Array.prototype.sort()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array/sort (accessed 2026-12-11).
[^typeof]: Mozilla contributors, *typeof*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/typeof (accessed 2026-12-11).
[^clone]: Mozilla contributors, *Window: structuredClone() method*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Window/structuredClone (accessed 2026-12-11).
[^tosorted]: Mozilla contributors, *Array.prototype.toSorted()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array/toSorted (accessed 2026-12-11).
[^map]: Mozilla contributors, *Array.prototype.map()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array/map (accessed 2026-12-11).
[^react-class]: Meta Open Source, *Component*, React reference. https://react.dev/reference/react/Component (accessed 2026-12-11).
