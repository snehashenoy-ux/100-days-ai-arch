# Day 12 · Massing Tetris

**Zoning, but make it Tetris.** Programme blocks fall onto a site drawn in section. Stack retail, office and housing inside the setbacks, the 8-floor height limit and the sky-exposure plane, and try to reach **FAR 5.0 in 30 pieces**.

▶ **Play:** https://snehashenoy-ux.github.io/100-days-ai-arch/day-12-massing-tetris/ · **Rules:** https://snehashenoy-ux.github.io/100-days-ai-arch/day-12-massing-tetris/rules.html

## Rules

| | |
|---|---|
| Board | Section through the site: 14 columns × 20 rows, one cell = one 3 m bay × one floor |
| Site | 12 buildable columns, 1 setback column each side (red hatch) |
| Envelope | Max 8 floors (GF–7F). From floor 6 up, the street side steps back 1 column per floor (sky plane) |
| Retail (orange) | Must touch the ground floor |
| Office (blue) | Anywhere inside the envelope |
| Housing (green) | Never on the ground floor |
| Score | `FAR = floor area inside the envelope / site area`, +0.10 per complete floor plate, −0.25 per broken rule |
| End | After 30 pieces. Verdict: **Zoning-perfect** (≥ 5.0), **Under-used site**, or **Over-built** (3+ rules broken) |

**Controls:** ← → move · ↑ rotate · ↓ soft drop · space hard drop · X send to the skip · P pause · R restart · M sound. On phones, use the on-screen pad.

## Run locally

```bash
python3 -m http.server 8712
```

Then open http://localhost:8712.

## Files

```plain text
index.html   # page, HUD, overlay, touch pad; p5.js 1.11.1 from cdnjs
rules.html   # how to play: every rule with a section diagram; log lines link here
rules.js     # site, envelope, programme rules, scoring (MT)
sketch.js    # game loop, input, drawing (p5 instance mode)
style.css    # same blueprint ink as the website
prompts.md   # how it was vibe-coded
```

## Design decisions

- **Section, not plan.** Gravity only makes sense in section, and setbacks plus a sky plane read clearly that way.
- **No line clears.** Floors are buildings, so they stay.
- **The skip.** 30 pieces is about 113 cells, but the legal envelope only holds 93. Without a way to bin pieces, every round would end in forced violations. So choosing what *not* to build is part of the game.
- **Illegal cells don't count as floor area,** and they also cost a penalty. Building in the setback never pays.

## What broke / what I'd do next

- _Fill in after playtesting: one bug the LLM introduced, and how you caught it._
- Real Eixample numbers (street-width-based heights), a daylight penalty for housing with no facade (link to Day 11), a leaderboard.
