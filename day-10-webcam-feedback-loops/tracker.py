# Script CHOP callbacks for /project1/day10/tracker (a copy of the tracker_code DAT in day_10.toe).
# Finds where the motion is (left/right) in the webcam and outputs it as channel x (0..1).
import numpy as np

NOISE_FLOOR = 0.06   # ignore pixel changes smaller than this (camera noise)
MIN_MOTION  = 1.5    # need at least this much total motion to update x; otherwise hold
MIRROR      = True   # True: moving your hand to YOUR right increases x

_state = {'x': 0.5}   # last known hand position (held when nothing moves)

def onSetupParameters(scriptOp):
    return

def onCook(scriptOp):
    absTime.frame  # keeps this cooking every frame
    a = op('motion').numpyArray(delayed=True)
    x = _state['x']
    total = 0.0
    if a is not None:
        m = a[:, :, :3].mean(axis=2)
        m = np.clip(m - NOISE_FLOOR, 0, None)
        total = float(m.sum())
        if total > MIN_MOTION:
            col = m.sum(axis=0)
            xs = np.linspace(0.0, 1.0, len(col))
            x = float((col * xs).sum() / total)
            if MIRROR:
                x = 1.0 - x
            _state['x'] = x
    scriptOp.clear()
    scriptOp.numSamples = 1
    scriptOp.appendChan('x')[0] = x
    scriptOp.appendChan('amount')[0] = total
