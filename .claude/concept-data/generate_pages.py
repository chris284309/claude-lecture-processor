#!/usr/bin/env python3
"""Generate base concept pages in Concepts/ from concepts-curated.json.

WARNING: without --only this rewrites EVERY concept page, including pages
that were already turned into articles. For a single new concept use
    python3 .claude/concept-data/generate_pages.py --only "<Concept Name>"
and then articleize the page with article-recipe.md."""
import json, os, re, glob, collections, sys

import datetime
from config import VAULT, CURATED as DATA, CONCEPTS_DIR as OUT
DATE = datetime.date.today().isoformat()
COLLAPSE_THRESHOLD = 12  # pages with more slides than this get collapsed callouts

rows = json.load(open(DATA))
ONLY = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None

# ---------- pass 1: read every referenced atomic note once ----------
note_info = {}  # path -> {title, topics, domains, slides[full paths], lecture_dir, course}

def lecture_dir_of(path):
    """Folder that contains the note's Atomic Notes dir."""
    parts = path.split("/")
    i = parts.index("Atomic Notes")
    return "/".join(parts[:i])

def lecture_label(ld):
    """Human label: 'Course A/Lecture 04' -> 'Course A Lecture 04';
    'Course B/Lectures/Lecture 00 Introduction' -> 'Course B Lecture 00 Introduction';
    'Course C/Lecture 07/07 - Vision Models' -> 'Course C Lecture 07 (Vision Models)'."""
    parts = ld.split("/")
    course = parts[0]
    rest = [p for p in parts[1:] if p not in ("Lectures", "Seminars")]
    if len(rest) == 2 and re.match(r"^\d+\w* - ", rest[1]):
        sub = rest[1].split(" - ", 1)[1]
        return f"{course} {rest[0]} ({sub})"
    return f"{course} " + " ".join(rest)

def resolve_short_embed(fname, ld):
    hits = glob.glob(os.path.join(VAULT, ld, "Folien Bilder*", fname))
    if hits:
        return os.path.relpath(hits[0], VAULT)
    return None

all_paths = sorted({n["path"] for r in rows for n in r["notes"]})
basename_count = collections.Counter(os.path.basename(p)[:-3] for p in all_paths)

for path in all_paths:
    full = os.path.join(VAULT, path)
    text = open(full).read()
    fm = re.match(r"^---\n(.*?)\n---", text, re.S)
    fmt = fm.group(1) if fm else ""
    topics = re.findall(r"topic/([\w/-]+)", fmt)
    domains = re.findall(r"domain/([\w-]+)", fmt)
    h1 = re.search(r"^# (.+)$", text, re.M)
    title = h1.group(1).strip() if h1 else os.path.basename(path)[:-3]
    ld = lecture_dir_of(path)
    slides = []
    for emb in re.findall(r"!\[\[([^\]]*Slide_[^\]]*?)\]\]", text):
        emb = emb.split("|")[0].strip()
        if "/" not in emb:
            r2 = resolve_short_embed(emb, ld)
            if r2: slides.append(r2)
        else:
            slides.append(emb)
    # dedupe, keep order
    seen = set(); uniq = []
    for s in slides:
        if s not in seen:
            seen.add(s); uniq.append(s)
    note_info[path] = {"title": title, "topics": topics, "domains": domains,
                       "slides": uniq, "lecture_dir": ld, "course": path.split("/")[0]}

# lecture dir -> MOC basename
moc_of = {}
for ld in {ni["lecture_dir"] for ni in note_info.values()}:
    mocs = glob.glob(os.path.join(VAULT, ld, "MOC*.md"))
    if mocs:
        moc_of[ld] = os.path.basename(sorted(mocs)[0])[:-3]

# ---------- co-occurrence for Related Concepts ----------
page_notes = {r["name"]: {n["path"] for n in r["notes"]} for r in rows}
related = {}
for name, notes in page_notes.items():
    counts = []
    for other, onotes in page_notes.items():
        if other == name: continue
        shared = len(notes & onotes)
        if shared: counts.append((shared, other))
    counts.sort(key=lambda x: (-x[0], x[1]))
    related[name] = counts[:8]

# ---------- yaml helpers ----------
def yq(s):
    return json.dumps(s, ensure_ascii=False)

def link_note(path):
    base = os.path.basename(path)[:-3]
    title = note_info[path]["title"]
    target = path[:-3] if basename_count[base] > 1 else base
    if target != title:
        return f"[[{target}|{title}]]"
    return f"[[{target}]]"

bad = [r["name"] for r in rows if re.search(r'[:/\\#^\[\]|]', r["name"])]
if bad:
    print("Invalid filename chars in:", bad); sys.exit(1)

os.makedirs(OUT, exist_ok=True)
written = 0
for r in rows:
    name = r["name"]
    if ONLY and name != ONLY:
        continue
    notes = r["notes"]
    central = [n["path"] for n in notes if n["role"] == "central"]
    mentioned = [n["path"] for n in notes if n["role"] != "central"]

    # dominant topic/domain tags from claim notes
    tc, dc = collections.Counter(), collections.Counter()
    for p in (central or [n["path"] for n in notes]):
        tc.update(note_info[p]["topics"]); dc.update(note_info[p]["domains"])
    topics = [t for t, _ in tc.most_common(3)]
    domains = [d for d, _ in dc.most_common(1)]

    L = ["---", f"date: {DATE}", "status: active"]
    if r["aliases"]:
        L.append("aliases:")
        for a in r["aliases"]:
            L.append(f"  - {yq(a)}")
    if r["covers"]:
        L.append("covers:")
        for c in r["covers"]:
            L.append(f"  - {yq(c)}")
    L.append("tags:")
    L.append("  - type/concept")
    for t in topics: L.append(f"  - topic/{t}")
    for d in domains: L.append(f"  - domain/{d}")
    L += ["---", "", f"# {name}", "",
          "<!-- DEFINITION -->", "", "---", "", "## Claims", ""]

    # group notes by lecture dir, central first within group
    by_ld = collections.OrderedDict()
    order = sorted({note_info[p]["lecture_dir"] for p in central + mentioned})
    for ld in order:
        by_ld[ld] = {
            "central": [p for p in central if note_info[p]["lecture_dir"] == ld],
            "mentioned": [p for p in mentioned if note_info[p]["lecture_dir"] == ld],
        }
    for ld, grp in by_ld.items():
        moc = f" · [[{moc_of[ld]}]]" if ld in moc_of else ""
        L.append(f"### {lecture_label(ld)}{moc}")
        L.append("")
        for p in grp["central"]:
            L.append(f"- {link_note(p)}")
        for p in grp["mentioned"]:
            L.append(f"- *Mentioned:* {link_note(p)}")
        L.append("")

    # slides: central notes only, grouped per lecture, deduped, sorted
    slide_groups = collections.OrderedDict()
    for ld in order:
        s = []
        for p in by_ld[ld]["central"]:
            s += note_info[p]["slides"]
        seen = set(); uniq = []
        for x in s:
            if x not in seen: seen.add(x); uniq.append(x)
        def slide_no(x):
            m = re.search(r"Slide_(\d+)", x)
            return int(m.group(1)) if m else 0
        uniq.sort(key=slide_no)
        if uniq: slide_groups[ld] = uniq
    total_slides = sum(len(v) for v in slide_groups.values())
    if slide_groups:
        L += ["---", "", "## Slides", ""]
        fold = "-" if total_slides > COLLAPSE_THRESHOLD else ""
        for ld, slides in slide_groups.items():
            L.append(f"> [!example]{fold} {lecture_label(ld)}")
            for s in slides:
                # Universal format: note-relative markdown with CommonMark
                # angle-bracket destination. Renders in Obsidian + Tolaria + Quartz.
                # Pages live in Concepts/, so cross-folder slides need the ../ prefix.
                m = re.search(r"Slide_(\d+)", s)
                alt = f"Slide {m.group(1)}" if m else os.path.basename(s)
                L.append(f"> ![{alt}](<../{s}>)")
            L.append("")

    if related[name]:
        L += ["---", "", "## Related Concepts", ""]
        for shared, other in related[name]:
            L.append(f"- [[{other}]] — shares {shared} note{'s' if shared>1 else ''}")
        L.append("")

    if r["covers"]:
        L += ["---", "", "## Covered Here", "",
              "*Finer-grained concepts treated on this page:* " + ", ".join(r["covers"]), ""]

    open(os.path.join(OUT, f"{name}.md"), "w").write("\n".join(L) + "\n")
    written += 1

print(f"Written {written} pages to {OUT}")
print(f"Pages with collapsed slides (> {COLLAPSE_THRESHOLD}): ", end="")
n_fold = 0
for r in rows:
    if ONLY and r["name"] != ONLY:
        continue
    text = open(os.path.join(OUT, f"{r['name']}.md")).read()
    if "> [!example]-" in text: n_fold += 1
print(n_fold)
