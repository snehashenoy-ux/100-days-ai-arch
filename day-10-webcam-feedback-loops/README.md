# Day 10 · Webcam Feedback Loops in TouchDesigner

A webcam fed into a feedback loop that zooms, rotates and warps every frame, so anything that moves leaves liquid trails. **My hand controls the trails.** Move it left and the image snaps back to the live camera. Move it right and I dissolve into the feedback.

There's no hand-tracking model. The network compares each frame with the previous one, finds where the motion is, and uses its horizontal position to set how much feedback is mixed in.

![still](media/still.png)

▶ **Video:** [`media/feedback_loops.mp4`](media/feedback_loops.mp4)

## Network

```
cam (Video Device In) ─┬─────────────────────────────────────────────────────┐
                       └─► feedback1 ─► transform1 ─► displace1 ─► fade ─────► mix (Cross) ─► loop_end ─► colour (Lookup) ─► out ─► recorder
                              ▲          ×1.01, 0.3°      ▲ noise1   ×0.98                   │            ▲ ramp1
                              └──────────────────────────────── feedback ────────────────────┘

cam ─┬─► prev (Cache, previous frame)
     └─► motion (Composite: Difference, 64×36) ─► tracker (Script CHOP) ─► smooth (One Euro) ─► cross_ctrl (0..1 → 0.3..0.95) ─► mix.Cross
```

- **Feedback loop:** `feedback1` reads `loop_end` from the previous frame. Each pass is zoomed 1.01×, rotated 0.3°, warped by animated noise (`absTime.seconds * 0.2`, weight 0.03) and faded to 0.98.
- **Cross, not Composite:** a Cross TOP blends the live camera with the loop. A Composite in *Add* mode blows out to white within a second; Cross keeps long trails at a steady brightness.
- **Colour:** a Lookup TOP maps brightness through a 4-key ramp (black → magenta → blue → orange).
- **Hand control:** `motion` is the per-pixel difference between this frame and the last, averaged down to a 64×36 grid. [`tracker.py`](tracker.py) takes the motion-weighted centre of that grid (mirrored, so it feels like a mirror), holds the last value when nothing moves, and a One Euro filter smooths the jitter.

## Files

| File | What it is |
|---|---|
| `day_10.toe` | TouchDesigner project (network in `/project1/day10`) |
| `tracker.py` | The Script CHOP callbacks, copied out of the `.toe` for reading |
| `media/feedback_loops.mp4` | 10 s recording (H.264, 1280×720) |
| `media/still.png` | Still frame |

The `.toe` also contains `mcp_webserver_base`, the [touchdesigner-mcp](https://github.com/8beeeaaat/touchdesigner-mcp) component I used to build the network with Claude. Delete it if you don't need it.

## Learnings

- A **Feedback TOP** locks its resolution when it's created. Mine was made before the camera started and got stuck at 128×128. Setting a fixed resolution on the loop fixed it.
- A **Script CHOP** that reads its own stored value (`fetch`) depends on itself and triggers a cook-loop warning. A plain module-level variable doesn't.
- TouchDesigner only cooks what something is looking at. The **Movie File Out** wrote nothing until its viewer was on.
- **H.264 export needs a Commercial licence.** On Non-Commercial it fails silently; MPEG-4 works, and I converted to H.264 afterwards.

## Next

- Swap frame differencing for real hand landmarks (MediaPipe) so only hands count, not heads.
- Drive the displacement weight from the microphone (Audio Device In CHOP).
