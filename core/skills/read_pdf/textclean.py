#!/usr/bin/env python3
"""Repair the text layer of a book without guessing, and keep a ledger of
every change so the page's Source section (and the citation review) can say
exactly what was corrected.

Library (one copy of what ten agents each rewrote):
  normalize_glyphs(text)                  ligatures, cp1252 controls, soft hyphens,
                                          ∆/Ω/µ lookalikes inside Greek words
  join_lines(lines, hyphens="dict")       one paragraph from printed lines; a hyphen at a
                                          line end is dropped only when the joined word is a
                                          word ("dict"), always kept ("keep"); logged
  defrag(text, bad_pairs=())              rejoin words split by a stray space ("tha t");
                                          only when neither half is a word and the join is
  strip_heads(lines, patterns)            drop running heads and bare folios
  apply_fixes(text, rules)                exact-once replacements; raises if any rule
                                          matches 0 or 2+ times (fail loudly, never silently)
  Ledger                                  collects every change; .source_note() for the page

Command line:
  textclean.py fixes RULES.json           apply {"path": [["old", "new"], ...]} to files,
                                          each pair exactly once (no sed -i, no quoting traps)

Words come from /usr/share/dict/words plus web2 and an archaic list (thou,
hath, ...). Give book-specific words with add_words().
"""
import json
import re
import sys

LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
CP1252 = {0x85: "…", 0x91: "‘", 0x92: "’", 0x93: "“", 0x94: "”", 0x96: "–", 0x97: "—", 0x95: "•"}
ARCHAIC = """thou thee thy thine ye hath doth dost art wilt shalt hast canst wouldst shouldst couldst
didst saith unto whereof thereof herein therein wherein whensoever whatsoever whosoever lo behold
aught naught ere oft amen selah""".split()


class Ledger:
    """Every change made to a source text, for the Source section."""

    def __init__(self):
        self.items = []

    def add(self, kind, before, after):
        self.items.append((kind, before, after))

    def source_note(self, limit=12):
        if not self.items:
            return "No scan errors were corrected."
        kinds = {}
        for k, b, a in self.items:
            kinds.setdefault(k, []).append((b, a))
        parts = []
        for k, pairs in kinds.items():
            shown = "; ".join(f"“{b}” read “{a}”" for b, a in pairs[:limit])
            more = f" and {len(pairs) - limit} more" if len(pairs) > limit else ""
            parts.append(f"{k}: {shown}{more}")
        return "Scanning errors corrected: " + ". ".join(parts) + "."


_WORDS = None


def words():
    global _WORDS
    if _WORDS is None:
        _WORDS = set(ARCHAIC)
        for p in ("/usr/share/dict/words", "/usr/share/dict/web2"):
            try:
                _WORDS.update(w.strip().lower() for w in open(p, encoding="utf-8", errors="ignore"))
            except OSError:
                pass
    return _WORDS


def add_words(ws):
    words().update(w.lower() for w in ws)


def isword(w):
    w = w.lower().strip(".,;:!?'’\"“”()[]")
    if not w:
        return False
    if len(w) == 1:
        return w in ("a", "i", "o")  # the dictionaries list every letter
    W = words()
    return w in W or (w.endswith("s") and w[:-1] in W) or (w.endswith("'s") and w[:-2] in W)


# ------------------------------------------------------------------ glyphs

GREEK = r"[Ͱ-Ͽἀ-῿]"


def normalize_glyphs(text, ledger=None):
    out = text
    for a, b in LIGATURES.items():
        out = out.replace(a, b)
    if re.search(r"[\x80-\x9f]", out):
        if ledger:
            for m in sorted(set(re.findall(r"[\x80-\x9f]", out))):
                ledger.add("control characters", repr(m), CP1252.get(ord(m), ""))
        out = out.translate(CP1252)
        out = re.sub(r"[\x80-\x9f]", "", out)
    out = out.replace("­", "")  # soft hyphen: invisible, breaks matching
    # lookalikes are only replaced inside Greek words; ∆ alone may be a real symbol
    def greek(m):
        w = m.group(0)
        fixed = w.replace("∆", "Δ").replace("Ω", "Ω").replace("µ", "μ")
        if fixed != w and ledger:
            ledger.add("look-alike signs (ohm, increment, micro) replaced by Greek letters", w, fixed)
        return fixed
    out = re.sub(rf"\S*{GREEK}\S*", greek, out)
    return out


# ------------------------------------------------------------------- lines

def join_lines(lines, hyphens="dict", ledger=None):
    """Join printed lines into one paragraph.

    hyphens="dict": "Mys-" + "teries" → "Mysteries" when the joined word is a
    word or the halves aren't; "self-" + "control" stays hyphenated when both
    halves are words and the join isn't. "keep": never drop a hyphen."""
    lines = [l.strip() for l in lines if l.strip()]
    if not lines:
        return ""
    out = lines[0]
    for l in lines[1:]:
        a = re.search(r"([A-Za-zÀ-ÿ']+)-$", out)
        b = re.match(r"([A-Za-zÀ-ÿ']+)", l)
        if a and b and not out.endswith(" -") and hyphens == "dict" and b.group(1)[0].islower():
            joined = a.group(1) + b.group(1)
            if isword(joined) or not (isword(a.group(1)) and isword(b.group(1))):
                out = out[:-1] + l
                if ledger:
                    ledger.add("hyphens at line ends rejoined", f"{a.group(1)}-{b.group(1)}", joined)
                continue
            out += l
        elif out.endswith("-") and not out.endswith(" -"):
            out += l
        else:
            out += " " + l
    return re.sub(r"[ \t]+", " ", out)


def defrag(text, bad_pairs=(), ledger=None):
    """Rejoin words split by a stray space: "tha t" → "that", "Pentagra m" →
    "Pentagram". Joins only when the join is a word and at least one half
    isn't. Real pairs it still joins wrongly go in bad_pairs, e.g. ("a", "n")."""
    bad = set(bad_pairs)
    toks = re.split(r"( +)", text)
    out, i = [], 0
    while i < len(toks):
        t = toks[i]
        if i + 2 < len(toks) and toks[i + 1] == " " and t and toks[i + 2]:
            a, b = t, toks[i + 2]
            core_b = re.match(r"([A-Za-z]+)(.*)", b)
            if re.fullmatch(r"[A-Za-z]+", a) and core_b and (a, core_b.group(1)) not in bad:
                j = a + core_b.group(1)
                if isword(j) and not (isword(a) and isword(core_b.group(1))):
                    out.append(a + b)
                    if ledger:
                        ledger.add("words split by a stray space rejoined", f"{a} {core_b.group(1)}", j)
                    i += 3
                    continue
        out.append(t)
        i += 1
    return "".join(out)


def strip_heads(lines, patterns=(), folios=True, ledger=None):
    """Drop running heads (regexes you give, matched on the whole line) and
    bare page numbers. Check the result: a numbered step that is only a number
    would go too."""
    rx = [re.compile(p) for p in patterns]
    out = []
    for l in lines:
        s = l.strip()
        if (folios and re.fullmatch(r"\d{1,4}", s)) or any(r.fullmatch(s) for r in rx):
            if ledger and not re.fullmatch(r"\d{1,4}", s):
                ledger.add("running heads dropped", s, "")
            continue
        out.append(l)
    return out


# ------------------------------------------------------------------- fixes

class FixError(Exception):
    pass


def apply_fixes(text, rules, ledger=None, kind="scan errors corrected"):
    """rules: [(old, new), ...], each must match exactly once. Raises FixError
    listing every rule that didn't, so a wrong guess never passes silently."""
    bad = []
    for old, new in rules:
        n = text.count(old)
        if n != 1:
            bad.append((old, n))
            continue
        text = text.replace(old, new)
        if ledger:
            ledger.add(kind, old, new)
    if bad:
        raise FixError("; ".join(f"{o!r} matches {n} times" for o, n in bad))
    return text


def fix_files(rules_by_path):
    """{path: [[old, new], ...]} applied to files, each pair exactly once.
    All files are checked before any is written."""
    new = {}
    errs = []
    for path, rules in rules_by_path.items():
        t = open(path, encoding="utf-8").read()
        try:
            new[path] = apply_fixes(t, [tuple(r) for r in rules])
        except FixError as e:
            errs.append(f"{path}: {e}")
    if errs:
        raise FixError("\n".join(errs))
    for path, t in new.items():
        open(path, "w", encoding="utf-8").write(t)
    return list(new)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "fixes":
        try:
            for p in fix_files(json.load(open(a[1], encoding="utf-8"))):
                print("fixed", p)
        except FixError as e:
            sys.exit(f"nothing written:\n{e}")
    else:
        print(__doc__)
