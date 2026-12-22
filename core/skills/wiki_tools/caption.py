"""Change one image's caption (and optionally its alt text) on one page, and nothing else.

    caption.py PAGE IMAGE [--caption TEXT | --caption-file F] [--alt TEXT] [--dry-run]
    caption.py PAGE --list

IMAGE is the image's path as written in the page (e.g. assets/foo.svg) or just its file name. The
image must appear exactly once on the page as ![alt](IMAGE "caption"), or the script stops without
writing. Straight double quotes in a new caption or alt are refused (they end the Markdown title early
and drop the figure from the review page): use “ ” or ‘ ’. --dry-run prints the old and new lines.
--list prints every image on the page with its caption, one per line.

Use it instead of one-off regex scripts (three agents each wrote one in review round 2). Review rows
are keyed by the image path, so changing an alt text is safe.
"""
import argparse
import os
import re
import sys

IMG = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)')


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page")
    ap.add_argument("image", nargs="?")
    ap.add_argument("--caption")
    ap.add_argument("--caption-file")
    ap.add_argument("--alt")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    if not argv:
        ap.print_help()
        return 2
    a = ap.parse_args(argv)
    text = open(a.page, encoding="utf-8").read()
    if a.list:
        for m in IMG.finditer(text):
            print(f"{m.group(2)}\t{m.group(1)[:60]}\t{(m.group(3) or '')[:100]}")
        return 0
    if not a.image:
        sys.exit("give IMAGE, or --list")
    cap = open(a.caption_file, encoding="utf-8").read().strip() if a.caption_file else a.caption
    if cap is None and a.alt is None:
        sys.exit("nothing to change: give --caption, --caption-file or --alt")
    for label, v in (("caption", cap), ("alt", a.alt)):
        if v is not None and '"' in v:
            sys.exit(f'straight double quote in the new {label}: use “ ” or ‘ ’')
        if v is not None and ("\n" in v or (label == "alt" and "]" in v)):
            sys.exit(f"the new {label} must be one line without ']'")
    hits = [m for m in IMG.finditer(text)
            if m.group(2) == a.image or os.path.basename(m.group(2)) == os.path.basename(a.image)]
    if len(hits) != 1:
        sys.exit(f"{a.image}: {len(hits)} matches on {a.page} (need exactly 1); nothing written")
    m = hits[0]
    alt = a.alt if a.alt is not None else m.group(1)
    new_cap = cap if cap is not None else (m.group(3) or "")
    new = f"![{alt}]({m.group(2)}" + (f' "{new_cap}"' if new_cap else "") + ")"
    if new == m.group(0):
        print("no change")
        return 0
    if a.dry_run:
        print("-", m.group(0))
        print("+", new)
        return 0
    open(a.page, "w", encoding="utf-8").write(text[:m.start()] + new + text[m.end():])
    print(f"updated {m.group(2)} on {a.page}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
