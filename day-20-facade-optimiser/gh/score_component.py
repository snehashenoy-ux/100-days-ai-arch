# -*- coding: utf-8 -*-
"""Day 20 · Score + log (GhPython, IronPython 2.7).

Objectives
    daylight  mean sky view (%) at 0.8 m over the room floor      → maximise
    heat      summer (Jun–Sep) clear-sky radiation on the glass, kWh → minimise

Galapagos only takes one number, so:
    fitness = w * daylight / d_ref - (1 - w) * heat / h_ref       (Galapagos: maximise)
d_ref and h_ref are the scores of the all-open facade, so both terms are 0..1.
Every evaluation is appended to the CSV when log is on: that is the Pareto data for Day 21.

Inputs
    apertures  list of 12 floats (the genes)
    sky_view   list, LB View Percent results
    heat_kwh   LB Incident Radiation total
    d_ref, h_ref, w, log (bool), csv (path)
Outputs
    daylight, heat, fitness, row
"""
import os
import datetime

vals = [float(a) for a in (apertures or [])]
sv = [float(v) for v in (sky_view or [])]
daylight = round(sum(sv) / len(sv), 3) if sv else None
heat = round(float(heat_kwh), 1) if heat_kwh is not None else None

weight = 0.5 if w is None else float(w)
fitness = None
if daylight is not None and heat is not None and d_ref and h_ref:
    fitness = round(weight * daylight / float(d_ref) - (1 - weight) * heat / float(h_ref), 5)

row = None
if fitness is not None:
    stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    fields = [stamp] + ["%.3f" % a for a in vals] + [str(daylight), str(heat), str(weight), str(fitness)]
    row = ",".join(fields)
    if log and csv:
        new = not os.path.exists(csv)
        folder = os.path.dirname(csv)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        with open(csv, "a") as f:
            if new:
                f.write(",".join(["time"] + ["a%02d" % i for i in range(len(vals))] +
                                 ["daylight_pct", "heat_kwh", "w", "fitness"]) + "\n")
            f.write(row + "\n")
