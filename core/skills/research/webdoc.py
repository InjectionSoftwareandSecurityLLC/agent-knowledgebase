#!/usr/bin/env python3
"""Read web documentation cheaply: fetch a page once, then search its text.

Reading a whole documentation page costs thousands of tokens; finding the two
sentences a claim needs costs a few hundred. Pages are kept as plain text in a
cache folder (use the scratchpad, never the repository) that cite_review.py
--cache also reads, so a page is downloaded once per batch.

  webdoc.py --cache DIR get URL [URL ...]       fetch; print size and first words
  webdoc.py --cache DIR find URL PHRASE [...]   passages holding each phrase (any case)
  webdoc.py --cache DIR show URL START [END]    lines START to END of the text
  webdoc.py --cache DIR quote URL TEXT          is TEXT in the page word for word? (exit 1 if not)

Options: --context N (lines around a hit, default 1), --max N (hits per phrase, default 5).
A page that is mostly scripts comes back nearly empty ("THIN"): use another
official page, the project's source repository, or leave the claim out.
"""
import argparse
import concurrent.futures
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cite_review  # noqa: E402

THIN = 600


def lines_of(url, cache):
    text = cite_review.cached_fetch(url, cache)
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def get(urls, cache):
    failed = 0

    def one(url):
        try:
            return url, lines_of(url, cache), None
        except Exception as e:  # noqa: BLE001 - report any failure
            return url, [], getattr(e, "code", None) or type(e).__name__

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for url, lines, err in pool.map(one, urls):
            size = sum(map(len, lines))
            if err:
                failed += 1
                print(f"FAILED {url} ({err})")
            else:
                print(f"{'THIN' if size < THIN else 'ok'} {url}: {len(lines)} lines, {size} chars: {' '.join(lines[:3])[:100]}")
    return 1 if failed else 0


def find(url, phrases, cache, context, most):
    lines = lines_of(url, cache)
    missing = 0
    for phrase in phrases:
        hits = [i for i, ln in enumerate(lines) if phrase.lower() in ln.lower()]
        if not hits:                              # inline code and links split sentences over lines
            squeezed = re.sub(r"\s+", "", phrase.lower())
            hits = [i for i in range(len(lines))
                    if squeezed in re.sub(r"\s+", "", "".join(lines[i:i + 8]).lower())
                    and squeezed not in re.sub(r"\s+", "", "".join(lines[i + 1:i + 9]).lower())]
        missing += not hits
        print(f"## {phrase}: {len(hits)} hit(s)")
        for i in hits[:most]:
            lo, hi = max(0, i - context), min(len(lines), i + context + 1)
            print(f"  [{lo + 1}-{hi}] " + " / ".join(lines[lo:hi])[:700])
    return 1 if missing else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--context", type=int, default=1)
    ap.add_argument("--max", type=int, default=5)
    ap.add_argument("command", choices=["get", "find", "show", "quote"])
    ap.add_argument("args", nargs="+")
    a = ap.parse_args()
    if a.command == "get":
        return get(a.args, a.cache)
    if len(a.args) < 2:
        ap.error(f"{a.command} needs a URL and something to look for")
    url, rest = a.args[0], a.args[1:]
    if a.command == "find":
        return find(url, rest, a.cache, a.context, a.max)
    if a.command == "show":
        start = int(rest[0])
        end = int(rest[1]) if len(rest) > 1 else start + 40
        for i, ln in enumerate(lines_of(url, a.cache)[start - 1:end], start):
            print(f"{i}: {ln[:1000]}")
        return 0
    src = cite_review.prepare_source(cite_review.cached_fetch(url, a.cache))
    bad = [f for f in cite_review.fragments(rest[0]) if cite_review.norm(f) not in src]
    for f in bad:
        print(f"✗ not in the page: {f[:80]}\n    {cite_review.diagnose(f, src)}")
    print("exact" if not bad else "NOT exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
