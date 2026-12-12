# Day 18 · Green View Index

How much of the view from the middle of a street is leaves? A segmentation model labels every pixel of ten street photos and ranks them by greenery, alongside how much is sky, cars, people, road and buildings. The strip shows the five greenest.

![The five greenest streets](media/strip.jpg)

| rank | street | green | sky | cars | road | buildings |
|---|---|---|---|---|---|---|
| 1 | Pondicherry (White Town) | **52.0 %** | 1.1 % | 4.1 % | 25.7 % | 14.9 % |
| 2 | Canadian suburb | **34.5 %** | 42.8 % | 4.5 % | 16.7 % | 1.4 % |
| 3 | São Paulo | **33.6 %** | 0.8 % | 0.0 % | 35.0 % | 30.6 % |
| 4 | UK student quarter | **28.0 %** | 19.8 % | 1.1 % | 27.5 % | 22.3 % |
| 5 | Los Angeles (Arts District) | **10.4 %** | 37.6 % | 2.4 % | 27.6 % | 17.5 % |
| 6 | Trieste | 3.5 % | 21.9 % | 5.7 % | 42.3 % | 26.2 % |
| 7 | Barcelona (Via Laietana) | 0.8 % | 28.9 % | 2.0 % | 15.9 % | 42.5 % |
| 8 | Oslo | 0.0 % | 23.7 % | 0.9 % | 11.1 % | 55.7 % |
| 9 | New York (42nd St) | 0.0 % | 8.8 % | 0.8 % | 42.4 % | 47.1 % |
| 10 | Tokyo (Shinjuku) | 0.0 % | 0.0 % | 3.9 % | 41.5 % | 39.9 % |

Pondicherry and São Paulo have almost no sky: the trees *are* the sky. The Canadian suburb is the only street that is green and open at once. The bottom three have no leaves in frame at all, so they're ordered by sky.

All ten, each photo as shot next to its segmentation: [media/before_after.jpg](media/before_after.jpg).

[![The reel: each of the top five gets segmented, then the ranking](media/reel_cover.jpg)](media/reel.mp4)

*[media/reel.mp4](media/reel.mp4): 21 s, 1080 × 1920. The top five, least green first, the winner last.*

## How it works

**Green View Index** is an urban-planning metric (Li et al., 2015, built on Yang et al., 2009): the share of a street-level view that is vegetation. Cities use it to compare streets for tree planting, because it measures the green a pedestrian actually sees, not the canopy seen from a satellite.

1. **Segment.** `segment.py` runs **SegFormer-B5** fine-tuned on **ADE20K** (150 classes) on each photo, at 1024 px on the long side, on the Mac's GPU (MPS). The logits are upsampled back to the photo's size, so every original pixel gets a class.
2. **Group.** The 150 classes are folded into seven groups: greenery (tree, grass, plant, field, flower, palm), sky, cars (car, bus, truck, van, motorbike, bicycle), people, road (road, sidewalk, path, earth), buildings, and other (signs, poles, fences, hills…).
3. **Count.** Each group's share of pixels is its percentage. Ranked by greenery (ties would be split by sky).
4. **Draw.** `make_media.py` makes the strip of the top five (each photo half as shot, half painted); `make_compare.py` makes the before/after sheet of all ten, photos fitted whole so nothing counted is cropped out.

Why SegFormer and not SAM, as the plan suggested: SAM cuts out regions but doesn't name them, so every region would need a second model (CLIP) to label it. A semantic segmentation model trained on street and indoor scenes gives a named class per pixel in one pass, which is exactly what a percentage needs.

## What it gets wrong

- **One photo per street.** The proper index averages several views (often 4 or 6 headings) per point, at many points along a street. One photo measures one framing: a step to the side changes the number.
- **Season.** Trieste has bare winter trees. The model labels bare branches as background, which is arguably right (the index measures leaves) but makes winter streets score low. Autumn leaves still count: the UK street's red and orange trees are labelled tree, not by colour.
- **Hills count as other.** Barcelona's view ends on the wooded Collserola hills, labelled "mountain": not counted as greenery. Counting it would lift Barcelona to 2.4 %, still last.
- **Not the same street type.** These are different cities, suburbs, times of day and focal lengths, a demo of the method, not a fair comparison. The fair version is five streets in one city, shot the same way.
- **Framing.** São Paulo is shot from across the road, facing a tree, not down the street's axis, so it measures one façade more than the street.

## Run it

```bash
../day-05-depth-point-cloud/.venv/bin/python segment.py      # streets/*.jpg → out/ (downloads the model once, ~340 MB)
../day-05-depth-point-cloud/.venv/bin/python make_media.py   # → media/strip.jpg (top 5)
../day-05-depth-point-cloud/.venv/bin/python make_compare.py # → media/before_after.jpg (all streets)
```

Uses Day 5's environment (torch, transformers, Pillow, imageio-ffmpeg). Drop street photos into `streets/` (not in the repo: the source photos are other photographers' work) and run all three again. `make_media.py reel` also renders a vertical reel.

## Learnings

- **Semantic** segmentation (a class per pixel) is what you want for "how much of X"; **instance** or promptable segmentation (SAM) is for "which object".
- ADE20K's 150 classes are fine-grained; the useful part is deciding the grouping. Is a hill greenery? Is a fence a building? Those choices move the numbers more than the model does.
- A metric reads best as a ranking with the evidence next to it: the half-painted photo shows the number isn't made up.
