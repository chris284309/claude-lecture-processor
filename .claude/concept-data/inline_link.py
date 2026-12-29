#!/usr/bin/env python3
"""Inline concept linker for atomic notes.

Wraps the first mention of each known concept in the INTRO PROSE BLOCK of each
atomic note as a wikilink to its concept page. Dry-run by default.
"""
import json, os, re, sys, unicodedata, glob

from config import VAULT, CURATED

# ---------------------------------------------------------------------------
# 1. Build surface -> canonical on-disk stem map
# ---------------------------------------------------------------------------
def build_surface_map():
    data = json.load(open(CURATED, encoding="utf-8"))
    # exact on-disk stems for Concepts/*.md (macOS -> NFD)
    disk_stems = {}
    for fn in os.listdir(os.path.join(VAULT, "Concepts")):
        if fn.endswith(".md"):
            stem = fn[:-3]
            disk_stems[unicodedata.normalize("NFC", stem)] = stem
    surfaces = []  # (surface_text, canonical_stem, case_sensitive, single_word)
    concept_stems = set()
    assoc = {}  # note_path -> set(concept_stem_nfc)
    for c in data:
        name = c["name"]
        stem = disk_stems.get(unicodedata.normalize("NFC", name), name)
        stem_nfc = unicodedata.normalize("NFC", stem)
        concept_stems.add(stem_nfc)
        for note in c.get("notes", []):
            assoc.setdefault(note["path"], set()).add(stem_nfc)
        surf_list = [name] + c.get("aliases", [])
        for s in surf_list:
            s = s.strip()
            if not s:
                continue
            acronym_like = (
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-'\.]*", s)
                and s.upper() == s
                and any(ch.isalpha() for ch in s)
            )
            # single_word = one alphabetic token (no space/hyphen), not acronym
            single_word = bool(re.fullmatch(r"[A-Za-z]+", s)) and not acronym_like
            surfaces.append((s, stem, bool(acronym_like), single_word))
    # de-dup surfaces, keep first mapping; longest first
    seen = {}
    for s, stem, cs, sw in surfaces:
        key = (s, cs)
        if key not in seen:
            seen[key] = (stem, sw)
    out = [(s, stem, cs, sw) for (s, cs), (stem, sw) in seen.items()]
    out.sort(key=lambda t: len(t[0]), reverse=True)
    return out, concept_stems, assoc

SURFACES, CONCEPT_STEMS, ASSOC = build_surface_map()

# Precompile regexes
COMPILED = []
for s, stem, cs, sw in SURFACES:
    flags = 0 if cs else re.IGNORECASE
    pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(s) + r"(?![A-Za-z0-9])", flags)
    COMPILED.append((pat, s, stem, cs, sw))

# GATE_SINGLE_WORD: when True, single-word generic surfaces only link if the
# curated data associates this note with that concept.
GATE_SINGLE_WORD = os.environ.get("GATE", "1") == "1"

# ---------------------------------------------------------------------------
# 2. Extract intro prose region from a note body
# ---------------------------------------------------------------------------
BOUNDARY = re.compile(r"^\s*(#{1,6}\s|!\[|>|\*\*\*|---|___|-\s|\*\s|\+\s|\d+\.\s|```|\|)")

def split_note(text):
    """Return (head, prose, tail) where prose is the intro block after H1."""
    # locate end of frontmatter
    fm_end = 0
    if text.startswith("---"):
        m = re.match(r"---\r?\n.*?\r?\n---\r?\n", text, flags=re.S)
        if m:
            fm_end = m.end()
    lines = text[fm_end:].split("\n")
    # find H1
    i = 0
    while i < len(lines) and not lines[i].lstrip().startswith("# "):
        i += 1
    if i == len(lines):
        return text, "", ""  # no H1 -> skip
    h1_idx = i
    # prose starts after H1, skipping leading blanks
    j = h1_idx + 1
    prose_start = j
    # collect until first boundary line (after at least entering content)
    k = prose_start
    started = False
    while k < len(lines):
        ln = lines[k]
        if ln.strip() == "":
            if started:
                # blank line: peek next non-blank; if boundary, stop
                nxt = k + 1
                while nxt < len(lines) and lines[nxt].strip() == "":
                    nxt += 1
                if nxt >= len(lines) or BOUNDARY.match(lines[nxt]):
                    break
            k += 1
            continue
        if BOUNDARY.match(ln):
            break
        started = True
        k += 1
    prose_lines = lines[prose_start:k]
    head = text[:fm_end] + "\n".join(lines[:prose_start]) + ("\n" if prose_lines or k < len(lines) else "")
    prose = "\n".join(prose_lines)
    tail_lines = lines[k:]
    tail = ("\n".join(tail_lines))
    # reconstruct with correct newline between prose and tail
    return head, prose, tail

# ---------------------------------------------------------------------------
# 3. Mask existing links, find matches, select, rewrite
# ---------------------------------------------------------------------------
LINK_SPAN = re.compile(r"\[\[.*?\]\]|\[[^\]]*\]\([^)]*\)|`[^`]*`")

def link_prose(prose, note_stem, note_relpath=None):
    if not prose.strip():
        return prose, []
    masked = [False] * len(prose)
    for m in LINK_SPAN.finditer(prose):
        for p in range(m.start(), m.end()):
            masked[p] = True
    note_nfc = unicodedata.normalize("NFC", note_stem)
    assoc_here = ASSOC.get(note_relpath, set()) if note_relpath else set()
    candidates = []
    for pat, surf, stem, cs, sw in COMPILED:
        stem_nfc = unicodedata.normalize("NFC", stem)
        if stem_nfc == note_nfc:
            continue  # self-link guard
        if GATE_SINGLE_WORD and sw and stem_nfc not in assoc_here:
            continue  # generic single word: require curated association
        for m in pat.finditer(prose):
            if any(masked[p] for p in range(m.start(), m.end())):
                continue
            candidates.append((m.start(), m.end(), len(surf), stem, m.group(0)))
    # sort: earliest first, longer surface first at same start
    candidates.sort(key=lambda t: (t[0], -t[2]))
    used_concepts = set()
    consumed = [False] * len(prose)
    chosen = []
    for start, end, ln, stem, text in candidates:
        cstem = unicodedata.normalize("NFC", stem)
        if cstem in used_concepts:
            continue
        if any(consumed[p] for p in range(start, end)):
            continue
        used_concepts.add(cstem)
        for p in range(start, end):
            consumed[p] = True
        chosen.append((start, end, stem, text))
    chosen.sort(key=lambda t: t[0])
    # build new prose
    out = []
    prev = 0
    added = []
    for start, end, stem, text in chosen:
        out.append(prose[prev:start])
        if text == stem:
            link = f"[[{stem}]]"
        else:
            link = f"[[{stem}|{text}]]"
        out.append(link)
        added.append((text, stem))
        prev = end
    out.append(prose[prev:])
    return "".join(out), added

def process(path, apply=False):
    text = open(path, encoding="utf-8").read()
    note_stem = os.path.splitext(os.path.basename(path))[0]
    head, prose, tail = split_note(text)
    if not prose.strip():
        return None
    relpath = os.path.relpath(path, VAULT)
    new_prose, added = link_prose(prose, note_stem, relpath)
    if not added:
        return {"path": path, "added": [], "prose": prose, "new_prose": new_prose}
    new_text = head + new_prose + ("\n" + tail if tail != "" or text.endswith("\n") else "")
    # safer reconstruction: replace prose substring once
    new_text = text.replace(prose, new_prose, 1)
    if apply:
        open(path, "w", encoding="utf-8").write(new_text)
    return {"path": path, "added": added, "prose": prose, "new_prose": new_prose,
            "new_text": new_text, "orig": text}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "stats"
    all_notes = sorted(glob.glob(os.path.join(VAULT, "*/**/Atomic Notes/*.md"), recursive=True))
    if mode == "stats":
        counts = []
        total_links = 0
        for p in all_notes:
            r = process(p, apply=False)
            n = len(r["added"]) if r else 0
            counts.append(n)
            total_links += n
        import collections
        dist = collections.Counter(counts)
        print(f"notes: {len(all_notes)}")
        print(f"notes getting >=1 link: {sum(1 for c in counts if c>0)}")
        print(f"total links: {total_links}")
        print(f"avg links per linked note: {total_links/max(1,sum(1 for c in counts if c>0)):.2f}")
        print("distribution (links -> #notes):")
        for k in sorted(dist):
            print(f"  {k:2d} links: {dist[k]} notes")
        # most-linked concepts
        cc = collections.Counter()
        for p in all_notes:
            r = process(p, apply=False)
            if r:
                for text, stem in r["added"]:
                    cc[stem]+=1
        print("\ntop 25 linked concepts:")
        for stem, n in cc.most_common(25):
            print(f"  {n:3d}  {stem}")
    elif mode == "apply":
        disk_nfc = {unicodedata.normalize("NFC", s) for s in CONCEPT_STEMS}
        total = 0
        changed = 0
        bad_targets = []
        structure_err = []
        for p in all_notes:
            orig = open(p, encoding="utf-8").read()
            orig_h1 = next((l for l in orig.splitlines() if l.lstrip().startswith("# ")), None)
            r = process(p, apply=True)
            if not r or not r["added"]:
                continue
            changed += 1
            total += len(r["added"])
            for text, stem in r["added"]:
                if unicodedata.normalize("NFC", stem) not in disk_nfc:
                    bad_targets.append((p, stem))
            new = open(p, encoding="utf-8").read()
            new_h1 = next((l for l in new.splitlines() if l.lstrip().startswith("# ")), None)
            # structure invariants: same line count, same H1, frontmatter unchanged
            if orig_h1 != new_h1:
                structure_err.append((p, "H1 changed"))
            if len(orig.split("\n")) != len(new.split("\n")):
                structure_err.append((p, "line count changed"))
            if orig.split("---")[:3] != new.split("---")[:3] and orig.startswith("---"):
                # frontmatter block (between first two ---) must be byte-identical
                def fm(t):
                    m = re.match(r"---\r?\n.*?\r?\n---\r?\n", t, flags=re.S)
                    return m.group(0) if m else ""
                if fm(orig) != fm(new):
                    structure_err.append((p, "frontmatter changed"))
        print(f"notes changed: {changed}")
        print(f"total links added: {total}")
        print(f"bad targets (non-existent concept file): {len(bad_targets)}")
        for p, s in bad_targets[:20]:
            print("   BAD:", s, "in", os.path.relpath(p, VAULT))
        print(f"structure errors: {len(structure_err)}")
        for p, e in structure_err[:20]:
            print("   ERR:", e, os.path.relpath(p, VAULT))
    elif mode == "examples":
        for p in sys.argv[2:]:
            full = os.path.join(VAULT, p)
            r = process(full, apply=False)
            print("="*90)
            print(p)
            print("-"*90)
            if not r:
                print("(no prose / skipped)"); continue
            print("ADDED:", ", ".join(f'{t}->{s}' for t,s in r["added"]) or "(none)")
            print("--- NEW PROSE ---")
            print(r["new_prose"])
            print()
