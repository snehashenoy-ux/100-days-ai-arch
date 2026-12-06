# How it was vibe-coded

Built with Claude Code from a list of small asks, one step at a time, with a check in the browser after each one.

1. **Starter.** "Write a single-file p5.js 1.11 game in instance mode. A 14×20 grid of 30 px cells. Falling tetrominoes, arrow keys to move, up to rotate, space to hard drop. Pieces lock when they land. No line clears. Use `millis()` for drop timing, not `frameCount`. Keep the grid as a 2D array of `null` or a piece type."
2. **Falling and locking** before anything architectural.
3. **Draw the site:** ground line, red hatched setbacks, dashed sky plane, 8-floor height line.
4. **Programme types:** colours and shape sets per type, plus a "next piece" preview showing its programme label.
5. **Rules check on lock:** setback, envelope, retail on ground, housing off ground. Each violation → penalty, flash, log line.
6. **HUD:** FAR live vs target, pieces left (30), violations count. End screen with final FAR, a one-line verdict and R to restart.
7. **Juice:** short WebAudio blips (no p5.sound), a screen shake on violation, floor labels GF–7F.
8. **Host** with GitHub Pages straight from this repo (the website card links here), plus on-screen buttons for phones.

## Where the plan changed while building

- **Rules moved to `rules.js`** so they're readable on their own, apart from the game loop.
- **The skip (X) was added.** The maths showed that 30 pieces can't all fit legally (113 cells vs 93 in the envelope).
- **`performance.now()` instead of `millis()`,** so timing also works in the touch-button handlers outside p5.
- **Ghost piece turns red** when its landing spot would break a rule. Players learn the envelope by seeing it.
- **Arrow keys and space return `false`** from `keyPressed`, so the page doesn't scroll. Other keys (Cmd+R, Tab) still reach the browser.

## What the LLM got wrong

_Fill in from your own playtest._
