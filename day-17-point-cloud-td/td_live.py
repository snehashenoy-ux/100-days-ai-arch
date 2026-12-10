# Runs INSIDE TouchDesigner, once per frame (the Execute DAT 'live_exec' calls tick()).
# Smoothed hand channels (hands_lag) → the live shader's uniforms + the camera.
#
#   pinch (thumb–index)      flat photo  →  real depth  →  street pulled out like an accordion
#   index fingertip          points around your finger twist like stirred water
#   index fingertip x        the camera swings around the street (parallax shows the depth)
#   second hand raised       the street dissolves into rising particles
import math

D = op('/project1/d17')
ORIG = (0.002, 0.814, 3.503)          # the photo's camera, in TD units (printed by prep_cloud.py)
TARGET = (0.3, 0.9, 0.3)              # roughly the middle of the room
Z_NEAR, Z_FAR = 2.3, -1.7             # z of the bed (nearest) and the window wall (farthest)
BASE_YAW, SWING = 18.0, 30.0          # degrees: resting angle, and how far your hand swings it
PINCH_LO, PINCH_HI = 0.15, 1.5        # pinch ratio for "closed" and "wide open" (measured: ~0.05 pinched, ~1.4 spread)

state = {'stretch': 1.0, 'push': 0.0, 'yaw': BASE_YAW, 'drift': 0.0}


def clamp(x, a=0.0, b=1.0):
    return min(max(x, a), b)


def ease(cur, goal, k):
    return cur + (goal - cur) * k


def ch(name, default=0.0):
    c = D.op('hands_lag')[name]
    return c.eval() if c is not None else default


def camera(yaw_deg):
    """Swing about TARGET from the photo's own camera, pulled back and up a little so depth reads."""
    ox, oy, oz = [o - t for o, t in zip(ORIG, TARGET)]
    a = math.radians(yaw_deg)
    k = 1.35
    x = (ox * math.cos(a) + oz * math.sin(a)) * k
    z = (-ox * math.sin(a) + oz * math.cos(a)) * k
    y = oy * k + 0.5
    return (TARGET[0] + x, TARGET[1] + y, TARGET[2] + z)


def ray(pos, aim, u, v, fov_deg, aspect):
    """World ray from the camera through screen point (u, v) in 0..1, v up. fov is horizontal."""
    f = [a - p for a, p in zip(aim, pos)]
    n = math.sqrt(sum(c * c for c in f))
    f = [c / n for c in f]
    right = [-f[2], 0.0, f[0]]
    n = math.sqrt(sum(c * c for c in right))
    right = [c / n for c in right]
    up = [right[1] * f[2] - right[2] * f[1], right[2] * f[0] - right[0] * f[2], right[0] * f[1] - right[1] * f[0]]
    th = math.tan(math.radians(fov_deg) / 2)
    sx, sy = (2 * u - 1) * th, (2 * v - 1) * th / aspect
    d = [f[i] + right[i] * sx + up[i] * sy for i in range(3)]
    n = math.sqrt(sum(c * c for c in d))
    return [c / n for c in d]


def tick():
    on1, on2 = ch('h1/on'), ch('h2/on')
    x, y = ch('h1/x', 0.5), ch('h1/y', 0.5)
    pinch = clamp((ch('h1/pinch', 1.0) - PINCH_LO) / (PINCH_HI - PINCH_LO))
    # 0..0.5 of the pinch = flat → real depth, 0.5..1 = real → 2.6× depth
    goal = pinch * 2 if pinch < 0.5 else 1 + (pinch - 0.5) * 3.2
    if on1 < 0.5:
        goal = 1.0                                         # no hand: the street rests at its real depth
    state['stretch'] = ease(state['stretch'], goal, 0.12)
    state['push'] = ease(state['push'], 1.0 if on1 > 0.5 else 0.0, 0.08)
    state['yaw'] = ease(state['yaw'], BASE_YAW + (0.5 - x) * SWING * (1 if on1 > 0.5 else 0), 0.04)
    state['drift'] = ease(state['drift'], clamp((ch('h2/y') - 0.15) / 0.4) if on2 > 0.5 else 0.0, 0.06)

    cam, tg, ren = D.op('cam'), D.op('target'), D.op('render')
    pos = camera(state['yaw'])
    cam.par.tx, cam.par.ty, cam.par.tz = pos
    cam.par.fov = 55
    tg.par.tx, tg.par.ty, tg.par.tz = TARGET
    d = ray(pos, TARGET, x, y, 55, ren.width / ren.height)

    g = D.op('pos_live')
    g.par.value0x = state['stretch']
    g.par.value1x = state['drift']
    g.par.value2x = absTime.seconds
    g.par.value3x, g.par.value3y, g.par.value3z = pos
    g.par.value4x, g.par.value4y, g.par.value4z = d
    g.par.value5x, g.par.value5y, g.par.value5z = 2.4 * state['push'], 0.10, 0.6
    g.par.value6x, g.par.value6y = Z_NEAR, Z_FAR
