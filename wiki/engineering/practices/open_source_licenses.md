---
title: Open Source Licenses
summary: "What the common open source licenses require, the difference between permissive and copyleft, how SPDX identifiers and expressions label a project's licence, and how to choose and check one."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Open Source Licenses

> **In short:** A licence is the permission slip that lets other people use your code. Permissive licences (MIT, BSD, Apache 2.0) let people do almost anything if they keep the notice. Copyleft licences (GPL, LGPL, AGPL) require that certain derived works are shared under the same terms. Label every project with an SPDX identifier, and read the licence text before relying on a summary. This page is engineering background, not legal advice.

Code without a licence is not free to use. The choosealicense.com site explains that a creative work, code included, is under exclusive copyright by default, so unless a licence says otherwise nobody else can copy, distribute or modify it without risk.[^nolicense] Publishing code on a hosting site does not change that for reuse.[^nolicense] A licence is how an author grants those rights, and the terms of the grant decide what you may build on top of the code.

## What "open source" means

The Open Source Initiative's Open Source Definition sets criteria a licence must meet, among them free redistribution, and permission to make modifications and derived works and to distribute them under the same terms as the original licence.[^osd] So "open source" is about the rights a licence grants, not about whether the source is visible. Code you can read but may not redistribute or modify is *source-available*, not open source.

## Two families

**Permissive licences** put few conditions on reuse. The MIT licence grants permission to use, copy, modify, merge, publish, distribute, sublicense and sell copies, subject to one condition: the copyright notice and permission notice must be included in all copies or substantial portions of the software.[^mit] BSD licences are similar in spirit. The Apache License 2.0 adds an explicit patent grant: each contributor grants a patent licence to make, use and sell the work, and that licence terminates for anyone who starts patent litigation alleging that the work infringes a patent.[^apache] Permissive code can be used inside proprietary products.

**Copyleft licences** require that distributed derivative works stay under the same licence. The GNU GPL version 3 requires that if you convey a covered work based on the program, you license the entire work, as a whole, under the GPL to anyone who comes into possession of a copy, and that you provide the Corresponding Source, defined as all the source needed to generate, install and run the work.[^gpl] Two variants adjust the scope:

- The **LGPL** is designed for libraries. It defines an *Application* as a work that makes use of an interface provided by the library but is not otherwise based on it, and a *Combined Work* separately, and it gives each its own terms.[^lgpl]
- The **AGPL** adds section 13, which says that if you modify the program, your version must offer all users interacting with it remotely over a network an opportunity to receive the Corresponding Source.[^agpl] That closes the gap in which a company runs modified GPL software as a service and never "distributes" it.

The practical consequence is about combining code. You can usually include permissive code in anything. Combining GPL code into a program you distribute generally means the whole program is under the GPL. Which uses count as "combining" is a question for a lawyer. The FSF's GPL FAQ discusses many such cases, including plug-ins and dynamic linking.[^faq]

## Comparing the common ones

| Licence | Family | Key condition |
|---|---|---|
| MIT | Permissive | Keep the copyright and permission notice |
| BSD 3-clause | Permissive | Keep the notices (read the text for the endorsement clause) |
| Apache 2.0 | Permissive | Give recipients the licence, mark changed files, keep notices; includes a patent grant |
| LGPL 3.0 | Weak copyleft | Changes to the library stay under the LGPL; applications may link |
| GPL 3.0 | Strong copyleft | Derived works distributed under the GPL, with source |
| AGPL 3.0 | Network copyleft | As GPL, plus source for users of a modified network service |

## SPDX identifiers

Free-text licence names are ambiguous (*BSD*, *GPL*). The SPDX License List fixes this by giving each licence and exception a standard short identifier, a full name and a permanent URL.[^spdxlist] Examples are `MIT`, `Apache-2.0`, `BSD-3-Clause`, `GPL-3.0-only` and `GPL-3.0-or-later`.[^spdxlist]

Two details cause errors. First, the bare identifiers `GPL-3.0` and `GPL-3.0+` are deprecated; the list marks them so, and says a deprecated identifier remains valid but should no longer be used, in favour of `GPL-3.0-only` and `GPL-3.0-or-later`.[^spdxlist] The distinction matters: "only" fixes you to version 3, and "or later" lets recipients choose a later version. Second, identifiers are case and punctuation sensitive; copy them from the list.

Identifiers combine into *licence expressions* with the operators `AND`, `OR`, `WITH` and `+`; `WITH` attaches an exception, as in `GPL-2.0-or-later WITH Bison-exception-2.2`.[^expr] `MIT OR Apache-2.0` means the recipient may choose either; `AND` means both sets of terms apply.

To label source files, SPDX recommends a single comment line at the top, for example `// SPDX-License-Identifier: MIT` or `/* SPDX-License-Identifier: MIT OR Apache-2.0 */`.[^spdxid] The REUSE specification builds on this with a comment header that pairs a copyright line (`SPDX-FileCopyrightText`) with the licence identifier.[^reuse]

<!-- check: run -->
```sh
set -e
cd "$(mktemp -d)"
mkdir src
printf '// SPDX-License-Identifier: MIT\npackage a\n' > src/a.go
printf '# SPDX-License-Identifier: Apache-2.0\nx = 1\n' > src/b.py
printf 'package c\n' > src/c.go            # forgot the header

# list the files that have no SPDX identifier
grep -rL 'SPDX-License-Identifier:' src
```

<!-- check: output -->
```text
src/c.go
```

A check like that in [continuous integration](../build_and_release/continuous_integration.md) catches a missing header before release.

## Choosing one

- **You want maximum reuse and don't mind proprietary use:** MIT or BSD, or Apache 2.0 if you want the explicit patent grant.
- **You want improvements to stay open:** GPL for applications, LGPL for libraries meant to be linked from any program, AGPL for network services.
- **You depend on others:** the licences of your dependencies constrain yours. List them, and check that they are compatible with how you ship.
- **You write code as part of a job:** check your employment terms before publishing it.

The site choosealicense.com, curated by GitHub, offers a short guide to the choice.[^choose] Pick one licence, put the full text in a `LICENSE` file at the repository root, name it in the README, and label source files. For a project with outside contributors, decide early whether you need a contributor agreement; choosealicense.com raises the same point for unlicensed projects.[^nolicense]

## Traps

- **No licence file.** The code is then not reusable by default, however public the repository.
- **Mixing incompatible licences.** Some pairs cannot be combined in one distributed work; check before you depend.
- **Copying a snippet.** A pasted function carries its licence. Track where code came from.
- **Changing the licence later.** You can relicense only what you own; with many contributors, you need their agreement.
- **Trusting a badge.** A package's metadata may claim one licence while the files say another. Verify against the text.
- **Assuming "free" means no conditions.** Even MIT requires keeping the notice.

## References

[^osd]: Open Source Initiative, *The Open Source Definition*. https://opensource.org/osd (accessed 2026-12-11).
[^mit]: Open Source Initiative, *The MIT License*. https://opensource.org/license/mit (accessed 2026-12-11).
[^apache]: The Apache Software Foundation, *Apache License, Version 2.0*, January 2004, section 3. https://www.apache.org/licenses/LICENSE-2.0.txt (accessed 2026-12-11).
[^gpl]: Free Software Foundation, *GNU General Public License, version 3*, sections 0 and 5. https://www.gnu.org/licenses/gpl-3.0.html (accessed 2026-12-11).
[^lgpl]: Free Software Foundation, *GNU Lesser General Public License, version 3*. https://www.gnu.org/licenses/lgpl-3.0.html (accessed 2026-12-11).
[^agpl]: Free Software Foundation, *GNU Affero General Public License, version 3*, section 13. https://www.gnu.org/licenses/agpl-3.0.html (accessed 2026-12-11).
[^spdxlist]: SPDX, *SPDX License List*. https://spdx.org/licenses/ (accessed 2026-12-11).
[^expr]: SPDX, *SPDX Specification 3.0.1, Annex B: SPDX license expressions*. https://spdx.github.io/spdx-spec/v3.0.1/annexes/spdx-license-expressions/ (accessed 2026-12-11).
[^spdxid]: SPDX, *Handling License Info*. https://spdx.dev/learn/handling-license-info/ (accessed 2026-12-11).
[^nolicense]: GitHub and contributors, *No License*, Choose a License. https://choosealicense.com/no-permission/ (accessed 2026-12-11).
[^choose]: GitHub and contributors, *Choose an open source license*. https://choosealicense.com/ (accessed 2026-12-11).
[^faq]: Free Software Foundation, *Frequently Asked Questions about the GNU Licenses*. https://www.gnu.org/licenses/gpl-faq.html (accessed 2026-12-11).
[^reuse]: Free Software Foundation Europe, *REUSE Specification, version 3.3*. https://reuse.software/spec-3.3/ (accessed 2026-12-11).
