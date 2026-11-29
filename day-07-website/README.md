# Day 07 · Website v0

**Live:** https://snehashenoy-ux.github.io · **Source:** [snehashenoy-ux/snehashenoy-ux.github.io](https://github.com/snehashenoy-ux/snehashenoy-ux.github.io)

A one-page portfolio for the challenge, in plain HTML, CSS and JS on GitHub Pages.

## Design: "blueprint brutal"

A mix of two references: black-and-white web brutalism (heavy 2px grid, huge Archivo Black type, pill buttons, marquee)
and a sci-fi HUD spec sheet (data rows, status panel, scanlines). Drawn in one ink on one paper, ice blue on navy,
so it reads as a cyanotype or construction drawing. A *Print* button flips it to a whiteprint.

Kept legible on purpose:
- IBM Plex Sans for anything you read, the VT323 pixel font only in the status panel
- one colour on navy (about 13:1 contrast), scanlines only over images, never over text
- videos play only while on screen, and never with `prefers-reduced-motion`
- keyboard focus outlines and a skip link

## How it's built

- Every project is one object in `PROJECTS` (`main.js`). Cards, the 100-square progress grid and the marquee are all generated from it.
- Previews are 720×900 (4:5) stills or 8–21 s muted H.264 loops at 1–2 MB, cut from each day's media with ffmpeg.
