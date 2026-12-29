#!/usr/bin/env python3
"""Compute data-driven Related MOCs (by shared-concept overlap) and add an
upward breadcrumb to each lecture MOC. Preview mode by default."""
import json, os, re, glob, sys, collections

from config import VAULT, CURATED, course_prefixes
CUR = json.load(open(CURATED, encoding="utf-8"))
PREFIX = course_prefixes()

# discover lecture MOCs
def course_of(rel):
    return next((c for c, p in PREFIX.items() if rel.startswith(p)), None)

mocs = {}  # stem -> dict(rel, folder, course)
for f in set(glob.glob(os.path.join(VAULT, "**/MOC - *.md"), recursive=True)):
    rel = os.path.relpath(f, VAULT)
    if rel.startswith("Concepts/"):
        continue
    if not re.search(r"/(Lecture|Seminar)", "/" + rel):
        continue
    c = course_of(rel)
    if not c:
        continue
    stem = os.path.splitext(os.path.basename(f))[0]
    mocs[stem] = dict(rel=rel, folder=os.path.dirname(rel), course=c)

# concept set per MOC (concepts whose notes live under the MOC's folder)
concept_set = collections.defaultdict(set)
concept_notecount = {c["name"]: c["n_notes"] for c in CUR}
for c in CUR:
    for note in c["notes"]:
        p = note["path"]
        for stem, m in mocs.items():
            if p.startswith(m["folder"] + "/"):
                concept_set[stem].add(c["name"])

def related(stem, k=5, min_overlap=2):
    mine = concept_set[stem]
    scores = []
    for other, m in mocs.items():
        if other == stem:
            continue
        shared = mine & concept_set[other]
        if len(shared) >= min_overlap:
            scores.append((len(shared), other, shared))
    scores.sort(key=lambda t: (-t[0], t[1]))
    out = []
    for n, other, shared in scores[:k]:
        top = sorted(shared, key=lambda s: (-concept_notecount.get(s, 0), s))[:3]
        out.append((other, mocs[other]["course"], mocs[stem]["course"], top, n))
    return out

def fmt_related_section(stem):
    rel = related(stem)
    if not rel:
        return None
    lines = ["## Related MOCs", ""]
    for other, ocourse, mycourse, top, n in rel:
        tag = "" if ocourse == mycourse else f" *({ocourse})*"
        lines.append(f"- [[{other}]]{tag} — shared concepts: {', '.join(top)}")
    return "\n".join(lines) + "\n"

TAIL_RE = re.compile(r"^##\s+(Related|Connections|Cross-Lecture|Cross-Course|Open Questions)", re.I)

def apply_one(stem):
    m = mocs[stem]
    path = os.path.join(VAULT, m["rel"])
    text = open(path, encoding="utf-8").read()
    orig = text
    lines = text.split("\n")
    did = []
    # 1. breadcrumb after H1
    if "Part of [[MOC - " not in text:
        h1 = next((i for i, l in enumerate(lines) if re.match(r"^#\s", l)), None)
        if h1 is not None:
            bc = f"*Part of [[MOC - {m['course']}]] · [[Home]]*"
            rest = lines[h1 + 1:]
            j = 0
            while j < len(rest) and rest[j].strip() == "":
                j += 1
            lines = lines[:h1 + 1] + ["", bc, ""] + rest[j:]
            did.append("breadcrumb")
    # 2. Related MOCs (skip if any form already present)
    if "Related MOC" not in text:
        sec = fmt_related_section(stem)
        if sec:
            # find insertion index among tail headings
            idx = next((i for i, l in enumerate(lines) if TAIL_RE.match(l)), None)
            block = sec.rstrip("\n").split("\n")
            if idx is not None:
                # ensure a blank line before our block
                ins = block + [""]
                lines = lines[:idx] + ins + lines[idx:]
            else:
                if lines and lines[-1].strip() != "":
                    lines.append("")
                lines += [""] + block + [""]
            did.append("related")
    new = "\n".join(lines)
    # collapse any accidental 3+ blank runs
    new = re.sub(r"\n{3,}", "\n\n", new)
    if not new.endswith("\n"):
        new += "\n"
    if new != orig:
        open(path, "w", encoding="utf-8").write(new)
    return did

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "preview"
    if mode == "apply":
        nb = nr = 0
        for stem in sorted(mocs):
            did = apply_one(stem)
            if "breadcrumb" in did: nb += 1
            if "related" in did: nr += 1
            print(f"  {'+bc' if 'breadcrumb' in did else '   '} {'+rel' if 'related' in did else '    '}  {stem}")
        print(f"\nbreadcrumbs added: {nb} | related-MOC sections added: {nr}")
        sys.exit(0)
    if mode == "preview":
        for stem in sys.argv[2:]:
            print("=" * 90)
            print(stem, "  [course:", mocs[stem]["course"], "]")
            print(f"breadcrumb:  *Part of [[MOC - {mocs[stem]['course']}]] · [[Home]]*")
            print("-" * 90)
            sec = fmt_related_section(stem)
            print(sec or "(no related MOCs >= min_overlap)")
    elif mode == "listall":
        for stem in sorted(mocs):
            rel = related(stem)
            cross = sum(1 for r in rel if r[1] != r[2])
            print(f'{stem[:46]:48s} {len(concept_set[stem]):3d} concepts  {len(rel)} related ({cross} cross-course)')
