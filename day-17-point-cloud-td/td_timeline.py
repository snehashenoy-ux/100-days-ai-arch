# Runs INSIDE TouchDesigner (the MCP's execute_python_script, or a Text DAT run with Ctrl+R).
# The 10-second loop as plain functions of the frame number, and a renderer that steps it
# frame by frame (no real-time recording, so no dropped frames).
#
#   exec(open(ROOT + 'td_timeline.py').read()); render(0, 60)   # in chunks, then 60-120, ...
#
# 0.0–1.2 s  camera sits at the photo's original camera: you only see the photo
# 1.2–4.0 s  it starts to orbit; the photo peels into depth, near points first
# 4.0–7.5 s  the orbit swings wide; the street dissolves from the back forward and rises like ash
# 7.5–10 s   it pulls back together while the camera returns: the last frame is the first frame
import math
import os

ROOT = '/Users/snehashenoy/Downloads/100-days-ai-arch/day-17-point-cloud-td/'
FR = ROOT + 'frames/'
D = op('/project1/d17')
FPS, N = 30, 300
ORIG = (0.001, 0.653, 1.594)          # Day 5's camera, in TD units (printed by prep_cloud.py)
TARGET = (0.9, 1.2, -2.2)             # roughly the middle of the street


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def state(f):
    s = f / float(FPS)
    lift = ss(1.2, 4.0, s) * (1 - ss(9.2, 9.9, s))          # invisible from the photo view, so it can reset
    drift = 0.78 * ss(4.0, 6.6, s) * (1 - ss(7.3, 9.6, s))   # peak < 1: the near facades still hold
    orbit = ss(1.0, 5.5, s) * (1 - ss(6.5, 10.0, s))          # 0 = photo view, 1 = widest
    return lift, drift, orbit, s


def camera(orbit):
    """Orbit about TARGET, starting from the photo's own camera. The aim point slides from
    straight ahead (exactly the photo framing) to TARGET, so frame 0 is the photo."""
    ox, oy, oz = [o - t for o, t in zip(ORIG, TARGET)]
    yaw = math.radians(45 * orbit)
    k = 1 + 0.75 * orbit
    x = (ox * math.cos(yaw) + oz * math.sin(yaw)) * k
    z = (-ox * math.sin(yaw) + oz * math.cos(yaw)) * k
    y = oy * k + 1.8 * orbit
    pos = (TARGET[0] + x, TARGET[1] + y, TARGET[2] + z)
    straight = (ORIG[0], ORIG[1], ORIG[2] - 3.8)
    w = ss(0.0, 0.35, orbit)
    aim = tuple(a + (b - a) * w for a, b in zip(straight, TARGET))
    return pos, aim


def apply(f):
    lift, drift, orbit, s = state(f)
    g = D.op('pos')
    g.par.value0x = lift
    g.par.value1x = drift
    g.par.value2x.expr = ''
    g.par.value2x = s
    pos, aim = camera(orbit)
    cam, tg = D.op('cam'), D.op('target')
    cam.par.tx, cam.par.ty, cam.par.tz = pos
    cam.par.fov = 65 - 12 * orbit                              # narrow the lens as it pulls back
    tg.par.tx, tg.par.ty, tg.par.tz = aim


def render(f0, f1):
    if not os.path.isdir(FR):
        os.makedirs(FR)
    ren = D.op('render')
    D.op('live_exec').par.active = False         # the hand-driven version (td_live.py) shares the camera
    D.op('points').par.instanceop = 'pos'
    for f in range(f0, min(f1, N)):
        apply(f)
        D.op('pos').cook(force=True)
        ren.cook(force=True)
        ren.save(FR + 'f_%03d.png' % f)
    return f1
