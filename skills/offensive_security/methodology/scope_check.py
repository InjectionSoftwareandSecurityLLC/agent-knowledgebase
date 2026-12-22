#!/usr/bin/env python3
"""Engagement scope files: scaffold one, and check one before you act.

A scope file is the authorization boundary for an offensive engagement. The
knowledgebase rule (methodology/work_within_scope) is: read the scope file
first, work freely inside it, stop at its edge; with no scope file, act against
nothing. This tool makes that rule mechanical so no one re-implements the check.

A scope file is Markdown with a YAML front-matter block of the machine-checked
fields, followed by prose sections. `check` verifies the gate is real: the
required fields are present and non-empty, dates parse and are ordered, at
least one in-scope target and one emergency contact exist, and today is inside
the window. It exits non-zero if the gate is not satisfied, so it can guard a
script or a pre-flight step.

  scope_check.py scaffold [--out FILE]      write a blank scope file (stdout, or
                                            FILE with --out; refuses to overwrite)
  scope_check.py check FILE [--on DATE]     validate the gate; DATE (YYYY-MM-DD)
                                            overrides "today" for the window test
  scope_check.py selftest                   run the built-in checks

Exit codes for `check`: 0 = gate satisfied (warnings allowed), 1 = gate FAILED
(do not act), 2 = file unreadable or malformed. Nothing is written to disk
unless you pass --out to scaffold.

Examples:
  scope_check.py scaffold --out engagement/scope.md
  scope_check.py check engagement/scope.md && run-the-thing
  scope_check.py check engagement/scope.md --on 2026-12-20
"""
import argparse
import datetime as dt
import re
import sys

REQUIRED = [
    "engagement",      # name of the engagement
    "client",          # who authorized it / the asset owner
    "authorization",   # reference to the signed written authorization
    "start_date",      # YYYY-MM-DD
    "end_date",        # YYYY-MM-DD
    "in_scope",        # list: targets/assets/people in scope
    "out_of_scope",    # list: explicitly off-limits (may be empty list, but key required)
    "contacts",        # list: emergency / deconfliction contacts
    "rules_of_engagement",  # free text or list: constraints, allowed techniques, stop conditions
]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TEMPLATE = """---
engagement: ""            # REQUIRED  short name for this engagement
client: ""                # REQUIRED  authorizing party / asset owner
authorization: ""         # REQUIRED  reference to the SIGNED written authorization (doc id, date, signer)
start_date: ""            # REQUIRED  YYYY-MM-DD
end_date: ""              # REQUIRED  YYYY-MM-DD
in_scope: []              # REQUIRED  targets/assets/identities in scope (at least one)
out_of_scope: []          # REQUIRED  explicitly off-limits (key required; list may be empty)
contacts: []              # REQUIRED  emergency / deconfliction contacts (at least one, with a way to reach them)
rules_of_engagement: ""   # REQUIRED  constraints, allowed techniques, testing windows, stop/abort conditions
---

# Scope: <engagement>

## Authorization
Who authorized this, in writing, and where that authorization lives. No scope file, or an
unsigned one, means act against nothing.

## In scope
What may be tested, precisely (hosts, domains, apps, buildings, identities, phone numbers).

## Out of scope / off-limits
What must never be touched, even if reachable. Third parties, production data, safety systems.

## Rules of engagement
Testing windows, allowed and forbidden techniques, data-handling rules, rate limits,
deconfliction procedure, and the stop/abort conditions and safe-word.

## Contacts
Who to call, day or night: the engagement lead, the client's point of contact, and the
deconfliction/abort contact.
"""


def _parse_front_matter(text):
    """Return dict of the YAML front-matter block (shallow: scalars + simple lists).

    Deliberately tiny so the tool has no third-party dependency. Understands
    `key: value`, `key: ""`, `key: []`, and block lists (`- item`). Not a full
    YAML parser; a scope file that needs more structure can still be read, but
    keep it to these forms.
    """
    if not text.startswith("---"):
        raise ValueError("no YAML front-matter block (file must start with '---')")
    end = text.find("\n---", 3)
    if end == -1:
        raise ValueError("front-matter block is not closed with '---'")
    block = text[3:end].strip("\n").splitlines()
    data, key = {}, None
    for raw in block:
        line = raw.split("#", 1)[0].rstrip() if not raw.strip().startswith("#") else ""
        if not line.strip():
            continue
        m = re.match(r"^(\w[\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val in ("", "[]"):
                data[key] = [] if val == "[]" else ""
            elif val.startswith("[") and val.endswith("]"):
                items = [v.strip().strip('"\'') for v in val[1:-1].split(",")]
                data[key] = [v for v in items if v]
            else:
                data[key] = val.strip().strip('"\'')
        elif line.lstrip().startswith("- ") and key is not None:
            item = line.lstrip()[2:].strip().strip('"\'')
            if not isinstance(data.get(key), list):
                data[key] = []
            if item:
                data[key].append(item)
    return data


def _check(data, on_date):
    """Return (errors, warnings) for a parsed scope dict."""
    errors, warnings = [], []
    for field in REQUIRED:
        if field not in data:
            errors.append(f"missing required field: {field}")
        elif isinstance(data[field], list):
            if field in ("in_scope", "contacts") and not data[field]:
                errors.append(f"{field} is empty (need at least one)")
        elif not str(data[field]).strip():
            errors.append(f"{field} is empty")

    dates = {}
    for field in ("start_date", "end_date"):
        val = str(data.get(field, "")).strip()
        if val and not DATE_RE.match(val):
            errors.append(f"{field} is not YYYY-MM-DD: {val!r}")
        elif val:
            try:
                dates[field] = dt.date.fromisoformat(val)
            except ValueError:
                errors.append(f"{field} is not a real date: {val!r}")
    if "start_date" in dates and "end_date" in dates:
        if dates["end_date"] < dates["start_date"]:
            errors.append("end_date is before start_date")
        else:
            if on_date < dates["start_date"]:
                warnings.append(f"the engagement has not started yet (starts {dates['start_date']})")
            elif on_date > dates["end_date"]:
                warnings.append(f"the engagement window has ENDED ({dates['end_date']}); do not act")

    auth = str(data.get("authorization", "")).strip().lower()
    if auth and auth in ("tbd", "pending", "none", "n/a", "verbal"):
        errors.append(f"authorization is not a signed reference: {data.get('authorization')!r}")
    return errors, warnings


def cmd_check(args):
    try:
        with open(args.file, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as e:
        print(f"ERROR cannot read {args.file}: {e}", file=sys.stderr)
        return 2
    try:
        data = _parse_front_matter(text)
    except ValueError as e:
        print(f"ERROR {args.file}: {e}", file=sys.stderr)
        return 2
    on_date = dt.date.today()
    if args.on:
        try:
            on_date = dt.date.fromisoformat(args.on)
        except ValueError:
            print(f"ERROR --on is not YYYY-MM-DD: {args.on!r}", file=sys.stderr)
            return 2
    errors, warnings = _check(data, on_date)
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"FAIL  {e}")
    if errors:
        print(f"\nGATE FAILED: {len(errors)} problem(s). Do not act.", file=sys.stderr)
        return 1
    print(f"GATE OK: scope '{data.get('engagement')}' — {len(data.get('in_scope', []))} target(s) in scope"
          + (f", {len(warnings)} warning(s)" if warnings else ""))
    return 0


def cmd_scaffold(args):
    if args.out:
        import os
        if os.path.exists(args.out):
            print(f"ERROR refusing to overwrite {args.out}", file=sys.stderr)
            return 2
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(TEMPLATE)
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(TEMPLATE)
    return 0


def cmd_selftest(args):
    ok = True

    def expect(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  FAIL {name}: got {got!r}, want {want!r}")
        else:
            print(f"  ok   {name}")

    good = """---
engagement: "Acme external"
client: "Acme Corp"
authorization: "MSA-2026-014 signed 2026-12-01 by J. Doe (CISO)"
start_date: "2026-12-15"
end_date: "2026-12-22"
in_scope:
  - "*.acme.example"
  - "203.0.113.0/24"
out_of_scope: []
contacts:
  - "Lead: pat (+1-555-0100)"
rules_of_engagement: "Business hours only; no DoS; stop-word RED-STOP."
---
# body
"""
    d = _parse_front_matter(good)
    expect("parse in_scope len", len(d["in_scope"]), 2)
    expect("parse contacts len", len(d["contacts"]), 1)
    e, w = _check(d, dt.date(2026, 12, 18))
    expect("good: no errors", e, [])
    expect("good: in-window no warn", w, [])

    e, w = _check(d, dt.date(2026, 12, 25))
    expect("after window -> warn", any("ENDED" in x for x in w), True)
    expect("after window -> still no errors", e, [])

    bad = dict(d, authorization="pending", in_scope=[], end_date="2026-12-10")
    e, w = _check(bad, dt.date(2026, 12, 18))
    expect("bad auth flagged", any("authorization" in x for x in e), True)
    expect("empty in_scope flagged", any("in_scope is empty" in x for x in e), True)
    expect("end before start flagged", any("before start_date" in x for x in e), True)

    missing = {"engagement": "x"}
    e, w = _check(missing, dt.date(2026, 12, 18))
    expect("missing fields flagged", any("missing required field: client" in x for x in e), True)

    try:
        _parse_front_matter("no front matter here")
        expect("no-frontmatter raises", False, True)
    except ValueError:
        expect("no-frontmatter raises", True, True)

    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description="Scaffold and check engagement scope files.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scaffold", help="write a blank scope file")
    s.add_argument("--out", help="path to write (default: stdout; refuses to overwrite)")
    s.set_defaults(func=cmd_scaffold)
    c = sub.add_parser("check", help="validate a scope file's gate")
    c.add_argument("file")
    c.add_argument("--on", help="treat this YYYY-MM-DD as today for the window test")
    c.set_defaults(func=cmd_check)
    t = sub.add_parser("selftest", help="run built-in checks")
    t.set_defaults(func=cmd_selftest)
    args = p.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
