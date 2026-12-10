# Day 17 · Stir a Photo with Your Finger (Hand Tracking → TouchDesigner)

One photo of an attic bedroom becomes 449k coloured points with an AI depth model. In TouchDesigner, MediaPipe hand tracking drives them live: pinch and the flat photo lifts into 3D, point and the room twists around your fingertip like stirred water, raise your other hand and it dissolves.

[![The room twisting around a fingertip, with the TouchDesigner network underneath](media/reel_cover.jpg)](media/reel.mp4)

*[media/reel.mp4](media/reel.mp4): 16 s, 1080 × 1920. The point cloud on top, the TouchDesigner network underneath (`make_stack.py`).*

It started as a timeline version on Day 5's Barcelona street: the photo peels into depth, drifts apart and settles back ([media/clip.mp4](media/clip.mp4)). That looked too much like Day 5, so the second half hands the same shader to your hands. The live section is below.

[![The street photo, peeling into depth, dissolving, settling back](media/stages.jpg)](media/clip.mp4)

```
cloud.ply (Day 5) ──► prep_cloud.py ──► cloud_td.ply + flat_td.ply ──► Point File In TOPs
                                                                          │
                       uLift · uDrift · uTime ──► GLSL TOP (drift.glsl) ◄─┘   one pixel = one point
                                                          │
                     Geometry COMP, instanced 421,500 × a 1.2 cm box ──► Render TOP ──► frames ──► make_clip.py
```

## How it works

### 1. Points as pixels
TouchDesigner's **Point File In TOP** loads a `.ply` as a texture: each pixel is one point, with x, y, z in its red, green and blue channels. 421,500 points fit in a 650 × 650 float texture. A second Point File In reads the r, g, b colour properties instead. A **Geometry COMP** with instancing turned on draws one tiny box per pixel, positioned by the first texture and coloured by the second. Everything after this is image processing on the position texture.

### 2. Flat photo ↔ 3D cloud, seamlessly
`prep_cloud.py` writes the points twice, in the same order:
- `cloud_td.ply`: the 3D points, converted from Day 5's Rhino convention (Z-up) to TouchDesigner's (Y-up), scaled to 1 unit = 10 m.
- `flat_td.ply`: every point slid **along its own camera ray** onto one plane in front of the original camera.

Seen from that camera, the two are pixel-identical. So frame 0 is just the photo, and the camera can start moving before the points leave the plane: the photo peels into depth instead of jumping.

### 3. One shader moves every point
`drift.glsl` runs on the GLSL TOP once per point per frame:
- **lift** blends flat → 3D, near points first;
- **drift** adds smooth noise and a slow rise, far points first, so the end of the street breaks up while the shopfronts still hold.

Only three numbers change over time (`uLift`, `uDrift`, `uTime`), plus the camera.

### 4. A timeline, not a live recording
`td_timeline.py` defines the 10 seconds as plain functions of the frame number and renders frame by frame with `Render TOP.save()`. There are no dropped frames and every run is identical. The camera orbits 45° around the street, rises and pulls back, while its aim slides from straight ahead (the photo framing) to the middle of the street.

| time | camera | points |
|---|---|---|
| 0–1.2 s | Day 5's original camera | flat: you see the photo |
| 1.2–4 s | starts orbiting | the photo peels into depth, near points first |
| 4–7.4 s | widest | the street drifts apart and rises, back to front |
| 7.4–10 s | returns | settles back into the photo |

## Live: the street follows your hand

The timeline version is a camera move. The live version hands the same shader to your fingers.

```
webcam ──► hand_osc.py (MediaPipe hands) ──OSC :7000──► OSC In CHOP ──► Lag CHOP
                                                                          │
             td_live.py, every frame: hands → uniforms + camera ◄─────────┘
                                   │
                    GLSL TOP (hands.glsl) ──► same instanced points ──► render ─┐
                    webcam, mirrored + fingertip dots (inset.glsl) ─────────────┴─► final ──► Movie File Out
```

| your hand | the street |
|---|---|
| **pinch** thumb to index | flat photo. Open them: it lifts into its real depth, then past it, pulled out like an accordion |
| **point** with the index finger | everything around your fingertip twists, like stirring water, and bulges toward you |
| **move** the finger left and right | the camera swings around the street, so the depth shows |
| **raise a second hand** | the street dissolves into rising particles, back to front. Lower it and it settles |

The stretch is the same trick as the flat ↔ 3D blend: each flat point and its 3D point sit on one camera ray, so pushing the `mix()` past 1 slides points further along their own rays. The finger needs a ray in world space: `td_live.py` builds it from the camera position, aim and field of view. The shader rotates every point around that ray by an angle that fades with distance. A rotation keeps each point at its distance from the axis, so nothing opens up; a first version pushed points outward and left a black hole.

The live version uses a second photo, an attic bedroom (`source/room.png`). `make_cloud.py` runs Day 5's depth model on it and remaps the depth to 1.2–5 m, then `prep_cloud.py --src data/room_cloud.ply --name room --scale 1.0` makes the TD files.

The webcam inset in the corner shows your hand next to its effect: that cause and effect is what makes the clip read.

## What it gets wrong

- **Smears at the far end.** A single photo only knows one depth per pixel, so the far end of the street stretches into streaks along the camera rays. From the side you can see that the cloud is a relief, not a model (see Day 5's README, "Why the cloud looks like a shell").
- **Render size.** The non-commercial TouchDesigner licence caps renders at 1280 px. Frames are 1024 × 1280 and scaled up to 1080 × 1350 in `make_clip.py`.
- **Point sprites didn't render** with instancing here, so each point is a 1.2 cm box (12 triangles × 421,500, still real time on an M-series GPU).

## Run it

```bash
../day-13-floor-plan-vectoriser/.venv/bin/python prep_cloud.py        # needs ../day-05-depth-point-cloud/cloud.ply → data/
```

In TouchDesigner, drag `point_cloud_drift.tox` into a project. The Point File In TOPs point at `data/` in this folder; change their File paths if you moved it. Then, from a Text DAT or the textport:

```python
exec(open('…/day-17-point-cloud-td/td_timeline.py', encoding='utf-8').read())
render(0, 100); render(100, 200); render(200, 300)       # → frames/
```

```bash
../day-13-floor-plan-vectoriser/.venv/bin/python make_clip.py          # → media/clip.mp4
```

### Live, with your hands

```bash
python3.12 -m venv .venv && .venv/bin/pip install "mediapipe==0.10.21" "opencv-python==4.10.0.84" python-osc
.venv/bin/python hand_osc.py            # run it from your own terminal: macOS asks for camera access
.venv/bin/python hand_osc.py --fake     # no camera: a scripted hand, to test the TouchDesigner side
```

MediaPipe 0.10.21 still ships the hand model inside the package (`mp.solutions.hands`). From 1.x the model is a separate download.

In TouchDesigner, set `rec` → Record on to save a take to `takes/` (the clean render, without the webcam). Then:

```bash
../day-13-floor-plan-vectoriser/.venv/bin/python make_stack.py takes/take.mov screen_recording.mov media/reel.mp4
```

## Learnings

- In TouchDesigner a point cloud is a **texture**. Moving 400k points is one shader pass, not a Python loop.
- Two point sets in the **same order** make any transition a `mix()`. Building the flat set by projecting along camera rays made the start invisible.
- A deterministic, frame-by-frame render beats screen-recording a real-time network for anything you'll post.
- Stagger effects by a property of each point (here, depth): "back to front" reads as a gesture; everything at once reads as noise.
- A hand is a good controller only once it's smoothed: raw MediaPipe landmarks jitter, so they go through a Lag CHOP and then ease per frame in Python.
- For a reel, show the cause next to the effect: a small mirrored webcam with the fingertips marked.
