# Day 08 · Competition Brief Parser

Every competition starts with someone retyping the area schedule into Excel. This hands that job to a
local LLM (Ollama, `qwen2.5:14b`): drop in a brief PDF, get back every space with its area and count as
a CSV, plus a programme chart.

![Before / after](media/before_after.png)

Reel: [media/reel.mp4](media/reel.mp4)

```
brief.pdf ──► pypdf (text per page) ──► pages that mention m² ──► Ollama + pydantic ──► checks ──► programme.csv + chart
```

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python parse_brief.py briefs/brief_01.pdf
.venv/bin/python parse_brief.py briefs/brief_01.pdf --pages 12-14       # skip page detection
.venv/bin/python parse_brief.py briefs/brief_01.pdf --model qwen2.5:7b  # faster, sloppier
```

Output goes to `out/<brief>/`: `programme.csv`, `programme.json`, `programme.png`, `before_after.png`.

### Reel

```bash
.venv/bin/python make_reel.py briefs/site_gallery.pdf     # after parse_brief.py has run on it
```

Makes `reel.mp4` (1080×1920, ~11 s) and `reel_cover.jpg`. The top half shows the real PDF page, with each
room highlighted as it's read. The bottom half shows the same room growing as a bar. At the end the bars sort
by size and the total is checked against the brief. Uses the ffmpeg bundled with `imageio-ffmpeg`.

## Don't trust the LLM, check it

The model fills a pydantic schema (`schema.py`): name, category, area of one unit, count, page and an
exact **quote** from the brief. Python then checks every row:

- **Is the quote really on that page?** If it isn't, the row is flagged `QUOTE NOT FOUND`.
- **Do the numbers match the quote?** `area_m2` or `area_m2 × count` has to come from a number in the
  quote (with sq ft → m² and range → midpoint allowed).
- **Several units but count = 1?** "6 rooms, 120 m² in total" with `count=1` gets flagged.
- **Does it add up?** The parsed total is compared with the brief's stated gross area.

Flagged rows stay in the CSV with `verified=False` and a note, and the chart marks them with `?`.

## Test brief

The test brief is a made-up 4-page brief with the usual traps: a range (80–100 m²), a total split
over 6 rooms, `3 x 20 m2`, an area in sq ft, a group total ("Administration (total 90 m2)") above
its sub-rooms, and a stated gross area of 1,500 m².

| model | spaces | parsed total | correct total | flagged |
|---|---|---|---|---|
| `qwen2.5:14b` | 11 / 11 | 1,466 m² | 1,466 m² | 0 |
| `qwen2.5:7b` | 11 / 11 | 1,326 m² | 1,466 m² | 3, all real errors (counts of 1, quotes from the wrong page) |

The 7b model got the counts wrong, and the checks caught every one of those errors.

## Real briefs

Three public competition briefs (`briefs/`, not committed, links below), all run with `qwen2.5:14b`:

| brief | pages | spaces found | parsed total | brief says | verified |
|---|---|---|---|---|---|
| [Site Gallery](https://worldarchitecture.org/cdnimgfiles/extuploadb/sitegallery_brief.pdf) (ArkxSite) | 14 | 10 / 10 | 505 m² | 505 m² net ✓ | 10 / 10 |
| [Art Center](https://worldarchitecture.org/cdnimgfiles/extupload/ArtCenter_Brief.pdf) (ArkxSite) | 14 | 12 / 12 | 560 m² | 560 m² net ✓ | 12 / 12 |
| [Museum of Architecture and Design, Helsinki](https://www.safa.fi/wp-content/uploads/2024/04/Competition-Brief_New-Museum-of-Architecture-and-Design-Helsinki-Finland.pdf) (2024), auto pages | 98 | 53 rows | 52,315 m² | 6,600 m² net | 8 / 53 |
| same, `--pages 59-61` | 98 | 14 rows | 5,467 m² | 6,600 m² net (−17%) | 3 / 14 |

**What worked:** short briefs with a clean schedule table (name ...... 40 m2) came out perfect, and the
totals matched to the m².

**What broke:** the Helsinki brief.
- Auto page detection pulled in 24 of 98 pages, including narrative pages about visitor personas.
  The model gave "DOUBTER" and "RECHARGER" 150 m² each. Every one of those rows was flagged: the
  quote wasn't on the page.
- Even on the right pages, the schedule is a two-column layout. Group areas are written as
  "~750 m²", with sub-spaces given as percentages of the group. The model did its own arithmetic
  (Entrance Hall 375 m² = 50% of 750) and ended up 17% short. The checks flagged 11 of 14 rows.
- The PDF itself also broke things: the Art Center PDF is encrypted (needs `cryptography`), and
  one Helsinki page has a drawing stream so large that pypdf gives up (falls back to pdfium).

The parser only does well on simple tables. The checks are the part I'd keep: they caught every
wrong row on all three briefs.

## Limits

- Text PDFs only. A scanned brief has no text layer and needs OCR first.
- Tables that pypdf flattens badly can still confuse the model. Use `--pages` to point at the right ones.
- Categories are the model's guess. Check them before you use the chart in a presentation.
