"""Webcam → MediaPipe hands → OSC → TouchDesigner (an OSC In CHOP on port 7000).

    .venv/bin/python hand_osc.py              # webcam, with a preview window (q to quit)
    .venv/bin/python hand_osc.py --fake       # no camera: a scripted hand, to test the TD side

Everything is sent in the mirrored image's frame (like looking in a mirror), x and y in 0..1
with y UP, so TD can use the numbers directly.

  /h1/on      1 while the main hand is visible (your right hand, or the only hand)
  /h1/x /h1/y index fingertip
  /h1/tx /h1/ty thumb tip
  /h1/pinch   thumb–index gap ÷ hand size: ~0.1 pinched, ~1.2 wide open
  /h2/on      1 while a second hand is visible
  /h2/x /h2/y its palm centre
  /h2/open    how open its fist is: ~0.8 fist, ~2 open palm
"""
import argparse
import math
import time

from pythonosc.udp_client import SimpleUDPClient

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_MCP = 0, 4, 8, 9
TIPS = (4, 8, 12, 16, 20)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def send_hand1(osc, pts):
    size = dist(pts[WRIST], pts[MIDDLE_MCP]) + 1e-6
    ix, iy = pts[INDEX_TIP]
    tx, ty = pts[THUMB_TIP]
    osc.send_message("/h1/on", 1.0)
    osc.send_message("/h1/x", ix)
    osc.send_message("/h1/y", 1 - iy)
    osc.send_message("/h1/tx", tx)
    osc.send_message("/h1/ty", 1 - ty)
    osc.send_message("/h1/pinch", dist(pts[THUMB_TIP], pts[INDEX_TIP]) / size)


def send_hand2(osc, pts):
    size = dist(pts[WRIST], pts[MIDDLE_MCP]) + 1e-6
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    spread = sum(dist(pts[t], pts[WRIST]) for t in TIPS) / len(TIPS) / size
    osc.send_message("/h2/on", 1.0)
    osc.send_message("/h2/x", cx)
    osc.send_message("/h2/y", 1 - cy)
    osc.send_message("/h2/open", spread)


def fake(osc):
    """A scripted hand: pinch opens and closes, fingertip sweeps, second hand rises and falls."""
    t0 = time.time()
    while True:
        t = time.time() - t0
        x, y = 0.5 + 0.3 * math.sin(t * 0.7), 0.5 + 0.2 * math.sin(t * 1.1)
        gap = 0.15 + 0.5 * (1 - math.cos(t * 0.9))
        osc.send_message("/h1/on", 1.0)
        osc.send_message("/h1/x", x)
        osc.send_message("/h1/y", y)
        osc.send_message("/h1/tx", x - 0.05)
        osc.send_message("/h1/ty", y - 0.05 - gap * 0.08)
        osc.send_message("/h1/pinch", gap)
        on2 = 1.0 if (t % 12) > 6 else 0.0
        osc.send_message("/h2/on", on2)
        osc.send_message("/h2/x", 0.2)
        osc.send_message("/h2/y", 0.3 + 0.4 * (0.5 - 0.5 * math.cos(t * 0.5)))
        osc.send_message("/h2/open", 1.6)
        time.sleep(1 / 60)


def live(osc, cam, preview):
    import cv2
    import mediapipe as mp

    cap = cv2.VideoCapture(cam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    hands = mp.solutions.hands.Hands(max_num_hands=2, model_complexity=1,
                                     min_detection_confidence=0.6, min_tracking_confidence=0.5)
    draw = mp.solutions.drawing_utils
    n, t0 = 0, time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            print("no camera frame: allow camera access for this app in System Settings → Privacy & Security → Camera")
            time.sleep(1)
            continue
        frame = cv2.flip(frame, 1)                                   # mirror
        res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        found = []
        if res.multi_hand_landmarks:
            for lm, hd in zip(res.multi_hand_landmarks, res.multi_handedness):
                pts = [(p.x, p.y) for p in lm.landmark]
                found.append((hd.classification[0].label, pts, lm))
        # main hand = your right hand (labels are for the mirrored image) or the only hand
        found.sort(key=lambda h: h[0] != "Right")
        if found:
            send_hand1(osc, found[0][1])
        else:
            osc.send_message("/h1/on", 0.0)
        if len(found) > 1:
            send_hand2(osc, found[1][1])
        else:
            osc.send_message("/h2/on", 0.0)
        n += 1
        if time.time() - t0 > 5:
            print(f"{n / (time.time() - t0):.0f} fps, hands: {len(found)}", flush=True)
            n, t0 = 0, time.time()
        if preview:
            for _, _, lm in found:
                draw.draw_landmarks(frame, lm, mp.solutions.hands.HAND_CONNECTIONS)
            cv2.imshow("hands → TouchDesigner (q quits)", cv2.resize(frame, (640, 360)))
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7000)
    ap.add_argument("--cam", type=int, default=0)
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--no-preview", action="store_true")
    a = ap.parse_args()
    osc = SimpleUDPClient(a.host, a.port)
    fake(osc) if a.fake else live(osc, a.cam, not a.no_preview)


if __name__ == "__main__":
    main()
