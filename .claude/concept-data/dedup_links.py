#!/usr/bin/env python3
"""Wikipedia-style link dedup for concept articles: keep the FIRST wikilink to
each concept in the article BODY (lead + sections, before ## Sources); unlink
later body occurrences (→ plain display text). Footer sections (Sources / Related
Concepts / Covered Here) are left untouched (they are navigational link lists).
Dry-run by default; pass 'apply' to write.
Usage: python3 .claude/concept-data/dedup_links.py [apply] "Concepts/<Name>.md" ..."""
import re, sys, os, unicodedata, glob

from config import VAULT
LINK = re.compile(r'\[\[([^\]|]+)(\|[^\]]*)?\]\]')

def dedup(text):
    # split off footer (everything from the first "## Sources") — leave untouched
    m = re.search(r'(?m)^## Sources\b', text)
    cut = m.start() if m else len(text)
    body, footer = text[:cut], text[cut:]
    seen = set(); removed = []
    def repl(mo):
        tgt = mo.group(1).strip()
        key = unicodedata.normalize('NFC', tgt)
        disp = (mo.group(2)[1:] if mo.group(2) else tgt)
        if key in seen:
            removed.append(tgt); return disp          # unlink repeat
        seen.add(key); return mo.group(0)              # keep first
    new_body = LINK.sub(repl, body)
    return new_body + footer, removed

if __name__ == "__main__":
    apply = len(sys.argv) > 1 and sys.argv[1] == "apply"
    files = [a for a in sys.argv[1:] if a != "apply"]
    if not files:
        sys.exit('usage: dedup_links.py [apply] "Concepts/<Name>.md" ...')
    total = 0
    for rel in files:
        p = os.path.join(VAULT, rel)
        t = open(p, encoding='utf-8').read()
        new, removed = dedup(t)
        total += len(removed)
        tag = "APPLIED" if apply else "would remove"
        print(f'{os.path.basename(rel):40s} {tag} {len(removed)} repeat-links: {removed}')
        if apply and new != t:
            open(p, 'w', encoding='utf-8').write(new)
    print(f'\nTotal repeat-links {"removed" if apply else "to remove"}: {total}')
