# Concept-Article Generation Recipe

Rewrites a `Concepts/<NAME>.md` page from the old layout (definition → bare atomic-note
links → separated slide callouts) into a **Wikipedia-style article** (flowing prose that
writes out the atomic notes, with slide images placed inline at the right moment).

**Gold reference:** once one concept page reads the way you want, name it here (for example
`Concepts/<Your Best Article>.md`) and imitate it for every later page. Until then, follow the
structure below.
**Model:** Sonnet. **All inputs are text — never read the slide PNG images.**

## Inputs to gather (all text)

1. **Curated metadata** for the concept:
   ```
   python3 -c "import json,sys; d=[c for c in json.load(open('.claude/concept-data/concepts-curated.json')) if c['name']=='<NAME>'][0]; json.dump(d,sys.stdout,ensure_ascii=False,indent=2)"
   ```
   Gives `notes` (each with `path` + `role` = central|mentioned), `aliases`, `covers`, `courses`.
2. **The existing page** `Concepts/<NAME>.md` — reuse its: lead definition; the per-lecture
   `## Claims` grouping with MOC links (→ becomes `## Sources`); the exact slide image paths
   and which lecture each belongs to; `## Related Concepts`; `## Covered Here`.
3. **Every assigned atomic note's body** — read the prose (after the H1, before the first
   slide/heading/`---`/`***`/list) of *every* note in the metadata (central **and** mentioned).
   Paths are in the metadata.
4. **Slide descriptions** — for each lecture that contributes slides on the existing page, read
   `<lecture-folder>/slide-descriptions.md` (lecture folder = a note path with `/Atomic Notes/<file>`
   removed). It is a per-slide table `| NN | description |`. Use it to (a) match the most relevant
   slide to each section and (b) write captions. If a lecture lacks this file, place its slides
   without captions (or omit) — do not read the PNGs.

## Output — overwrite `Concepts/<NAME>.md`

Follow the gold reference if you have one. Structure:

1. **Keep the YAML frontmatter unchanged.**
2. **H1** = concept name.
3. **Lead paragraph** — the existing definition, lightly polished. **Strip self-links:** any
   `[[<NAME>]]` or `[[<NAME>|text]]` or link to one of the concept's `aliases` → plain text.
4. **`##` article sections** — synthesise the atomic notes into flowing prose in a logical order.
   **You decide** which notes get their own prose treatment and which fold into a short closing
   **"… beyond / connections"** section — usually the `central` notes drive the sections and the
   `mentioned` notes go to the closing section, but promote a mentioned note into prose if it
   genuinely deserves it. **Every assigned atomic note must appear somewhere** (prose or closing
   section); skip only genuine duplicates, and say so in your report.
   - **Preserve** the inline `[[Other Concept]]` links found in the atomic-note prose (they enrich
     the wiki). **Strip only self-links** (target == concept name or an alias).
5. **Inline slides** — place ONE relevant slide per major section, as a standalone image on its own
   line using the EXACT path from the existing page:
   `![Slide NN](<../Course/Lecture NN/Folien Bilder/Slide_NN.png>)`
   immediately followed by a blank line and a one-line ***italic caption*** written from that
   slide's row in `slide-descriptions.md`. Pick the slide whose description best matches the
   section. Don't force one into every section; **3–6 inline slides total** is typical. **No bottom
   gallery / "Slide Deck" section.**
6. Then `---`, then footer:
   - **`## Sources`** — lead-in `*This article synthesises the following atomic notes.*` then the
     per-lecture grouping of atomic-note links + MOC link, copied from the existing page's Claims
     (keep the `*Mentioned:*` markers).
   - **`## Related Concepts`** — copy from the existing page.
   - **`## Covered Here`** — copy from the existing page if present.

**Portability:** only standard Markdown + `[[wikilinks]]` + `![alt](<../path>)` images. No Dataview,
no plugins, no HTML, no image-size hints. Keep umlauts/paths exactly as on disk (NFC/NFD).

## Style: abbreviations & formulas (Wikipedia standard)

The target register is Wikipedia. Follow its conventions closely.

**Abbreviations (Wikipedia MOS:ABBR):**
- **Introduce every abbreviation on first use**: full term followed by the abbreviation in
  parentheses — `First-Order Logic (FOL)`, or when it is a concept link `[[First-Order Logic]] (FOL)`.
  Use the abbreviation thereafter.
- **Never use an abbreviation before introducing it.** Check the LEAD too — if the lead is the first
  place a term appears, introduce the abbreviation there.
- **Do not abbreviate a term used only once or twice** — spell it out; introducing an abbreviation
  you barely reuse only adds noise.
- Introduce each abbreviation exactly once (its first occurrence), then reuse it.

**Links (Wikipedia MOS:REPEATLINK):**
- **Link the first occurrence of each concept once, in the article body** (lead counts as the first
  occurrence). Do NOT relink the same concept in later sections. Preserve the other-concept links
  lifted from the atomic-note prose only for their *first* appearance; write later mentions as plain
  text.
- The footer link-lists (`## Sources`, `## Related Concepts`, `## Covered Here`) are exempt — they
  are navigational lists and keep their links.
- A deterministic post-pass (`.claude/concept-data/dedup_links.py apply "<file>"`) enforces this:
  it keeps the first body wikilink to each concept and unlinks later body repeats. Run it after
  writing; you do not need to hand-dedup, but do not deliberately over-link either.

**Formulas & notation:**
- **Prose first** (Wikipedia explains in words; a formula only supports). After any non-trivial
  formula, add a one-line reading of what its symbols mean.
- **Simple math → Unicode** (subscripts ₁ ₂ ᵢ, superscripts ² ³, operators ∧ ∨ → ¬ □ σ Σ). This
  renders everywhere.
- **NEVER use raw ASCII `_` or `^` in prose** — they trigger Markdown italics/superscript and break
  rendering (`□_PROF □_PAIR` renders as garbled italics). For multi-character subscripts/superscripts
  or any real structure, use **LaTeX**: inline `$...$` (e.g. `$T_{\text{Arrow}}$`,
  `$\Box_{\text{PROF}}\,(p_1 \wedge \dots \wedge p_n \to \sigma)$`), or block `$$...$$` for a set-off
  equation. Obsidian + Quartz render LaTeX (KaTeX). Keep formulas sparing.

## Validate before finishing (fix any failures, then re-check)

```
python3 -c "
import glob,os,re,unicodedata
NAME='<NAME>'; ALIASES=set()  # fill ALIASES from metadata
stems={unicodedata.normalize('NFC',os.path.splitext(os.path.basename(f))[0]) for f in glob.glob('**/*.md',recursive=True)}
t=open(f'Concepts/{NAME}.md',encoding='utf-8').read()
dead=[m.group(1) for m in re.finditer(r'\[\[([^\]|]+)(?:\|[^\]]*)?\]\]',t) if unicodedata.normalize('NFC',m.group(1).strip()) not in stems]
selfl=[m.group(1) for m in re.finditer(r'\[\[([^\]|]+)(?:\|[^\]]*)?\]\]',t) if m.group(1).strip()==NAME or m.group(1).strip() in ALIASES]
imgd=[m.group(1) for m in re.finditer(r'!\[[^\]]*\]\(<([^>]+)>\)',t) if not os.path.exists(os.path.normpath(os.path.join('Concepts',m.group(1))))]
print('dead links:',dead); print('self-links:',selfl); print('dead images:',imgd)
"
```
All three lists must be empty. **Also** scan for raw `_`/`^` left in prose (should be none — all
notation must be inside `$...$`, a `[[link]]`, `![img](...)`, or `` `code` ``):
```
python3 - <<'PY'
import re
t=open("Concepts/<NAME>.md",encoding='utf-8').read()
m=re.sub(r'\$[^$]*\$','',t); m=re.sub(r'\[\[[^\]]*\]\]','',m); m=re.sub(r'!\[[^\]]*\]\([^)]*\)','',m); m=re.sub(r'`[^`]*`','',m)
print('raw _/^ tokens:', re.findall(r'\S*[_^]\S*', m))
PY
```

## Final report (return as your message)

- notes → prose sections vs. closing section vs. skipped-as-duplicate (with reason)
- number of inline slides placed
- validation result (dead links / self-links / dead images — must all be 0)
