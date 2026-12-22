---
title: PHP
summary: "What PHP is for, its release and support policy, type declarations and strict mode, and reference counting with a cycle collector."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# PHP

> **In short:** PHP is a general-purpose scripting language especially suited to web development. It has optional type declarations with an opt-in strict mode, and manages memory by reference counting plus a cycle collector. The newest release is 8.6, from 19 November 2026; each branch gets two years of active support and two more of security fixes.

The PHP site describes PHP as a popular general-purpose scripting language that is especially suited to web development.[^home]

## Releases and support

Every release branch is fully supported for two years from its initial stable release, then for two additional years for critical security issues only.[^sv] The supported-versions page lists PHP 8.6 (released 19 Nov 2026), 8.5 (20 Nov 2025), 8.4 (21 Nov 2024) and 8.3 and 8.2 in security-only support or ending soon: 8.2 reaches the end of security support on 31 Dec 2026, and 8.4's active support ends on 31 Dec 2026.[^sv] A project should be on a branch that still receives fixes, and plan the upgrade a release ahead.

## Types

By default PHP coerces a value of the wrong type into the expected scalar type if it can. A per-file strict mode, `declare(strict_types=1);`, accepts only exact matches (an int may pass where a float is declared) and otherwise throws a `TypeError`.[^types] Use strict mode in new code, plus declared parameter, return and property types. See [Type Systems Compared](type_systems_compared.md).

## Memory

A PHP value lives in a container called a zval, with a reference count; the manual has a chapter on reference counting basics and a following one on collecting cycles.[^rc] The manual's garbage-collection section is where to look when memory grows in long-running processes (queue workers, daemons). See [Memory Management Compared](memory_management_compared.md).

## Tooling

Composer is the dependency manager for PHP.[^composer] Pair it with a static analyzer and a formatter in CI.

## Choosing it

Pick PHP to extend or maintain an existing PHP system, or where hosting and CMS ecosystems decide the matter. It is rarely chosen for non-web work. See [Choosing a Language](choosing_a_language.md).

## References

[^home]: The PHP Group, *PHP*, home page. https://www.php.net/ (accessed 2026-12-11).
[^sv]: The PHP Group, *Supported Versions*. https://www.php.net/supported-versions.php (accessed 2026-12-11).
[^types]: The PHP Group, *Type declarations*, PHP Manual. https://www.php.net/manual/en/language.types.declarations.php (accessed 2026-12-11).
[^rc]: The PHP Group, *Reference Counting Basics*, PHP Manual. https://www.php.net/manual/en/features.gc.refcounting-basics.php (accessed 2026-12-11).
[^composer]: Composer team, *Composer*. https://getcomposer.org/ (accessed 2026-12-11).
