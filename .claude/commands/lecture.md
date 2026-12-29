# /lecture - End-to-End Lecture Processing

Process a lecture transcript with the full pipeline: slides, summary, atomic notes, MOC, and (optionally) the **concept-wiki layer**, which keeps one article per concept across all lectures and updates it whenever a new lecture adds notes on that concept.

## Usage

```
/lecture {transcript-path}
```

Or from a lecture folder (auto-detects the transcript):
```
/lecture
```

## What It Does

```
┌──────────────────────────────────────────────────────────────────────┐
│ NOTE PRODUCTION                                                        │
│  1. SLIDES       Detect/convert PDF slides                            │
│  2. DESCRIBE     Generate slide-descriptions.md (Haiku, MANDATORY)    │
│  3. PREPROCESS   Clean transcript (remove filler, timestamps)         │
│  4. CALIBRATE    Read style guide + reference example                 │
│  5. SUMMARY      Create structured outline                            │
│  6. ATOMIC       Extract 12-18 notes (uses slide-descriptions)        │
│  7. VERIFY       Slide-verifier visual check + style checklist        │
│  8. MOC          Build lecture Map of Content (4-6 sections)          │
├──────────────────────────────────────────────────────────────────────┤
│ CONCEPT-WIKI INTEGRATION   (only if the wiki root has a Concepts/ layer)│
│  9. CONCEPT PASS Match new concepts vs existing pages → UPDATE/CREATE │
│ 10. INLINE LINKS Link first concept mentions in new notes' prose      │
│ 11. NAV REFRESH  Lecture-MOC breadcrumb + Related MOCs; course MOC /  │
│                  Concept Index                                        │
│ 12. VALIDATE     Central validation of touched pages                  │
├──────────────────────────────────────────────────────────────────────┤
│ 13. REPORT       Summary of everything created/updated               │
└──────────────────────────────────────────────────────────────────────┘
```

**Wiki root** = the folder that holds your course folders (`{Course}/Lecture {NN}/…`), the
`Concepts/` folder and `.claude/concept-data/`. Steps 9-12 run **only if the wiki root has
`.claude/concept-data/concepts-curated.json`**. Without it they are skipped automatically, and the
command behaves like a notes-and-MOC pipeline. See "Setting up the concept layer" at the end.

---

## PART A — Note Production (Steps 1-8)

### Step 1: Slide Detection

1. Look for `Folien Bilder/` with `Slide_*.png` files.
2. Else look for a PDF (in the lecture folder or a `Folien/` subfolder).
3. If a PDF is found, offer to run `/pdf-to-images`.
4. If no slides at all → webinar mode (continue without).

### Step 2: Generate Slide Descriptions (MANDATORY if slides exist)

`slide-descriptions.md` is the cheap text index every later step reads instead of the PNGs.
**Never** let downstream steps read slide images directly.

**Preferred (text-only, cheapest):** if a slide PDF exists, extract text with `pdftotext -layout`
and have a **Haiku** agent condense each page into a one-line description. No image reads needed.

**Fallback (vision):** if no usable PDF, have a **Haiku** agent view each slide (resize any image
>2000px first — Haiku multi-image limit) and describe it.

**Output format** (exact — later steps parse this table):
```markdown
# Slide Descriptions

Generated from: {source}
Slides: {N} total

| Slide | Content |
|-------|---------|
| 01 | Title slide: {Lecture title}, {Course name} |
| 02 | {Main concept}: {key terms / formula / diagram} |
...
```
Descriptions: what the slide teaches (key terms, formulas, matrices), ≤15 words each, numbers
zero-padded (`01`, `02`, …), one row per slide aligned to the PNGs.

**Image resize helper (vision fallback only):**
```python
from PIL import Image
def resize_for_api(image_path, max_dim=1900):
    img = Image.open(image_path)
    if max(img.size) <= max_dim: return img
    r = max_dim / max(img.size)
    return img.resize((int(img.width*r), int(img.height*r)), Image.LANCZOS)
```

### Step 3: Transcript Preprocessing

Save a cleaned `transcript-clean.md` (keep the original). Remove timestamps, filler ("um/uh/you
know/like"), single-speaker labels, repeated words, inaudible markers, excess whitespace. Preserve
all substantive content, technical terms, formulas, and multi-speaker dialogue labels. ~10-20% token
savings. Skip with `--no-preprocess`.

### Step 4: Style Calibration

1. Read `.claude/skills/lecture-processing-style.md`.
2. *(Optional)* Review the MOC of a previously processed lecture for Mermaid style.
3. Targets: **12-18 atomic notes**, 4-6 MOC sections (prose + tables), ≤15 Mermaid nodes.

### Step 5: Processing Mode

Ask the user:
```
Found: {transcript} ({word count} words)
Slides: {N} in Folien Bilder/ (or "None")

1. Summary only
2. Atomic only
3. Full pipeline (recommended) — Summary → Atomic → MOC → [Concept-Wiki Integration]
4. Custom
```

### Step 6: Execute (Summary → Atomic → MOC)

**Summary** — invoke `transcript-summarizer`; apply tags immediately; save beside the transcript.

**Atomic** — invoke `atomic-extractor`:
- `slide-descriptions.md` MUST exist. Match concepts→slides by reading it (one file read). **Never**
  guess from the transcript ("this slide" is unreliable); **never** view slides individually.
- **Slide embeds in atomic notes use full relative wikilink paths**:
  `![[{Course}/Lecture {NN}/Folien Bilder/Slide_{NN}.png]]` — never short `![[Slide_NN.png]]`
  (multiple courses share slide filenames → ambiguous resolution).
- Note titles must be **complete statements**, not topic labels.
- The user approves the idea list + slide assignments.

**MOC** — invoke `moc-builder` (Mode 4). Propose 4-6 sections from the atomic notes; Mermaid if 8+
notes; save beside the transcript as `MOC - {Topic}.md`.

### Step 7: Verification

**7a. Slide verification** (`slide-verifier`, Haiku) — visually compare each linked slide against the
note's title/claim; verdicts VERIFIED / PARTIAL / MISMATCH; suggest replacements from
`slide-descriptions.md`; edits only the `slides:` frontmatter + `## Slides` section. Skip in webinar
mode or with `--skip-slide-verify`.

**7b. Checklist** — atomic count 12-18; titles are statements; slide links use full paths; MOC 4-6
sections; Mermaid ≤15 nodes.

### Step 8: Lecture MOC finalised

At this point the lecture folder has: `slide-descriptions.md`, `transcript-clean.md`,
`Summary - …`, the `Atomic Notes/`, and `MOC - {Topic}.md`. Proceed to Part B if the wiki root has
a concept layer; otherwise go to Step 13. (Without a concept layer, `link-suggester` can still be
run on the new notes to propose connections.)

---

## PART B — Concept-Wiki Integration (Steps 9-12)

> All scripts + the article recipe live in `.claude/concept-data/` under the wiki root:
> `article-recipe.md`, `inline_link.py`, `dedup_links.py`, `related_mocs.py`, `generate_pages.py`,
> `config.py`, `courses.json`, and the source of truth `concepts-curated.json`.
> **Run every `python3 .claude/concept-data/…` command with the working directory set to the wiki
> root** (or set `WIKI_ROOT`), because the scripts resolve all paths from there.

### Step 9: Concept Pass — the core phase

**Goal:** fold the new lecture's atomic notes into the concept layer **without ever creating a
duplicate concept page.** Existing concepts get *updated*; only genuinely new ideas get a new page.

#### 9a. Extract candidate concepts
Read the new lecture's atomic notes and propose, for each note, the concept(s) it is **central** or
**mentioned** for, plus candidate `aliases`/`covers`.

#### 9b. Dedup against the existing inventory — MANDATORY, never skip
Load the existing inventory from `concepts-curated.json` (every `name` + its `aliases`) and, for
context, `Concepts/Concept Index.md`. For each candidate concept, in order:
1. **Surface match** — case-insensitive, alias-aware, NFC-normalised: if the candidate's name or any
   alias equals an existing concept name or alias → it **IS that existing concept**.
2. **Semantic match** — if no surface hit, compare against the closest existing names; if it is the
   same idea under a different label (e.g. candidate "SGD" vs existing "Stochastic Gradient
   Descent"), treat it as the **existing** concept and record the new label as an added alias.
3. **Otherwise → NEW concept.**

Produce a plan:
- `UPDATE`: `{existing concept page ← [new notes + their roles + any new slides]}`
- `CREATE`: `{new concept: notes, proposed aliases, covers, courses}`

#### 9c. Approval checkpoint
Show the user the plan explicitly, e.g.:
```
Concept Pass plan for {Course} Lecture {NN}:

UPDATE (attach new notes to existing pages):
  • Reinforcement Learning  ← 2 new notes, slides 12,13
  • Utility Function        ← 1 new note
CREATE (genuinely new concept pages):
  • Proximal Policy Optimization (aliases: PPO)
```
The user confirms or corrects (merge a "CREATE" into an existing page, or split a wrong merge).
**Do not generate pages before approval.**

#### 9d. Update the curated JSON (source of truth)
In `concepts-curated.json`: append the new notes (`{path, role}`) to matched existing concepts (add
the new `course` to their `courses` if needed, bump `n_notes`); add complete entries for new concepts
(`name, aliases, covers, courses, n_notes, notes`). Everything downstream reads this file.
Schema: see `concepts-curated.example.json`.

#### 9e. (Re)generate the concept pages — articles, per the recipe
The concept page is a **derived artifact** — regenerate, don't hand-patch.
- **Existing page that gained notes** → re-run the article generator following
  `.claude/concept-data/article-recipe.md` (Sonnet). Because the recipe reads the curated metadata +
  every assigned note body + each lecture's `slide-descriptions.md`, the new notes and new slides are
  incorporated automatically. Then `python3 .claude/concept-data/dedup_links.py apply "Concepts/{name}.md"`.
- **New concept** → first build the base page with
  `python3 .claude/concept-data/generate_pages.py --only "{name}"` (frontmatter, per-lecture sources,
  slide list, Related Concepts by shared notes), then articleize it via the recipe; dedup.
  **Never run `generate_pages.py` without `--only`** once pages have been articleized: it rewrites
  every page.
- Concept-page slides use the portable inline format `![Slide NN](<../{Course}/Lecture {NN}/Folien Bilder/Slide_NN.png>)`
  with a one-line italic caption from that lecture's `slide-descriptions.md` (NOT the atomic-note
  wikilink format). Follow all recipe style rules (abbreviations introduced on first use; no raw
  `_`/`^` — LaTeX for real notation; each concept linked once per article).

### Step 10: Inline concept links in the new atomic notes
After 9d (so new concepts are valid targets), link the first mention of each known concept in the new
notes' prose:
```
GATE=1 python3 .claude/concept-data/inline_link.py apply
```
(Only the intro prose block; first-occurrence-per-concept; no self-links; NFC/NFD-exact targets — all
enforced by the script. It processes every atomic note under the wiki root; that is fine, because it
is idempotent and skips already-linked first mentions. `GATE=1` links single generic words only
where the curated data associates the note with that concept.)

### Step 11: Navigation refresh
1. `python3 .claude/concept-data/related_mocs.py apply` — adds the breadcrumb
   (`*Part of [[MOC - {Course}]] · [[Home]]*`) + `## Related MOCs` (shared-concept overlap) to the
   new lecture MOC. Idempotent. A brand-new course must first be added to `courses.json`.
2. Add the new lecture MOC to its course MOC (`MOC - {Course}.md`) with a one-line focus entry, and add
   newly created concepts to `Concepts/Concept Index.md`.

### Step 12: Validate touched pages
Run the validation from `article-recipe.md` over every created/updated concept page. Each must be
**0 dead links / 0 self-links / 0 dead images / 0 raw `_`/`^` outside `$…$` / 0 body link-dupes**.
Strip `$$…$$` block math **before** `$…$` inline in the raw-notation check. Fix and re-validate any
failure before reporting.

---

## Step 13: Report

```markdown
## Lecture Processing Complete — {Course} Lecture {NN}

**Source:** {transcript}   **Slides:** {N} linked

### Notes
- Summary: [[Summary - {Title}]]
- Atomic notes: {N} created
- Lecture MOC: [[MOC - {Topic}]]  (breadcrumb + Related MOCs added)

### Concept layer
- Concept pages UPDATED: {list}
- Concept pages CREATED: {list}
- Inline concept links added to new notes: {N}
- Course MOC / Concept Index: updated

### Validation
- Touched concept pages: {n} — all clean (0/0/0/0/0)
```

---

## Style Consistency

Read before processing: **Style Guide** `.claude/skills/lecture-processing-style.md`;
**Reference** *(optional)* your first processed lecture; **Templates** `Templates/Lecture MOC Template.md`,
`Templates/Lecture Atomic Note Template.md`; **Concept-article gold reference** *(optional)* the
concept page you name in `article-recipe.md`.

### Default Targets (90-min lecture)
| Output | Target |
|--------|--------|
| Atomic notes | **12-18** (coarse concepts, not fine definitions) |
| MOC sections | **4-6** (prose intro + table per section) |
| Mermaid | **≤15 nodes**, no subgraphs |
| Summary | ~250-300 lines (~10:1 compression) |

**Atomic granularity:** extract coarse concepts; combine related sub-ideas into one note (e.g. one
"Nash equilibrium captures strategic stability" note, not three variant notes). **Titles are complete
statements**, never topic labels.

---

## Options

```
/lecture --skip-slides          # Don't detect/offer slides
/lecture --skip-summary         # Atomic notes only
/lecture --skip-moc             # No MOC
/lecture --skip-links           # No inline concept links (Step 10)
/lecture --skip-slide-verify    # No slide-verifier (Step 7a)
/lecture --skip-concepts        # Skip Part B entirely (notes/MOC only, no concept-wiki update)
/lecture --quick                # Summary only
/lecture --no-preprocess        # Skip transcript cleaning
/lecture --atomic-count 8-10    # Override atomic target
```

`--skip-concepts` is implied automatically when the wiki root has no `concepts-curated.json`.

---

## Integration

Orchestrates:
- `/pdf-to-images` — slide conversion
- `transcript-summarizer`, `atomic-extractor`, `slide-verifier` (Haiku), `moc-builder`, `link-suggester`
- **Concept-wiki:** `.claude/concept-data/` — `article-recipe.md` (the concept-article spec),
  `inline_link.py`, `dedup_links.py`, `related_mocs.py`, `generate_pages.py`, `config.py`,
  `courses.json`, `concepts-curated.json` (source of truth)

## Folder Structure (after processing)
```
{wiki root}/
├── {Course}/Lecture {NN}/
│   ├── transcript.md · transcript-clean.md
│   ├── Folien Bilder/Slide_*.png · slide-descriptions.md
│   ├── Summary - {Title}.md
│   ├── MOC - {Topic}.md              # + breadcrumb + Related MOCs
│   └── Atomic Notes/*.md             # + inline concept links
├── {Course}/MOC - {Course}.md        # course MOC
├── Concepts/*.md                     # UPDATED/CREATED concept articles
├── Concepts/Concept Index.md
└── .claude/concept-data/concepts-curated.json   # updated
```

## Setting up the concept layer

1. Copy `.claude/concept-data/` to your wiki root.
2. Copy `courses.example.json` to `courses.json` and list your course folders.
3. Create `concepts-curated.json` (schema in `concepts-curated.example.json`). For an existing set of
   atomic notes, ask Claude to propose the concept list, with aliases, from the notes, and approve it
   before writing the file. After that, every `/lecture` run keeps it up to date through Step 9.
4. Build the first pages with `python3 .claude/concept-data/generate_pages.py`, then articleize
   them one by one with `article-recipe.md`.

## Token notes
- Haiku for slide-descriptions (from PDF text, no image reads) — cheapest.
- Sonnet for concept-article (re)generation (text-in/text-out via the recipe).
- Transcript preprocessing + `slide-descriptions.md` reuse keep the note-production phase cheap.
