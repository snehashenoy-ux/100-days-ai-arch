"""Day 11 · build the training set for the daylight surrogate.

Random massings of the Day 09 Eixample block (4 wing heights, 6–30 m) go through
Day 09's sun-hours engine (same method as Ladybug's LB Direct Sun Hours, 21 March,
08:00–18:00, Barcelona). Only the courtyard is analysed.

    .venv/bin/python make_dataset.py --n 800            # → data/samples.csv
    .venv/bin/python make_dataset.py --n 800 --workers 6

Resumable: rows already in the CSV are kept, and only the missing ones are run.
"""
import argparse
import csv
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "day-09-sun-hours-advisor"))   # reuse Day 09, don't copy it
import massing  # noqa: E402
import sun      # noqa: E402

CSV = HERE / "data" / "samples.csv"
INPUTS = ["h_north", "h_east", "h_south", "h_west"]
OUTPUTS = ["court_pct_2h", "court_mean_h"]
COLS = ["id"] + INPUTS + OUTPUTS + ["gfa_m2", "seconds"]
RULE_H = 2.0


def blocked_fast(origins, d, tris, eps=1e-4):
    """Same Möller–Trumbore test as Day 09's sun._blocked, rewritten as matrix products.

    With s = origin − v0, every per-triangle dot product splits into
    (origins @ vector.T) − (v0 · vector), so the (points × triangles) work runs
    as three BLAS matmuls instead of einsum. About 9× faster on one core, identical results.
    """
    v0 = tris[:, 0]
    e1, e2 = tris[:, 1] - v0, tris[:, 2] - v0
    p = np.cross(d, e2)                    # s·p        → u
    a = np.cross(e1, d)                    # (s×e1)·d   = s·(e1×d)  → v
    b = np.cross(e1, e2)                   # (s×e1)·e2  = s·(e1×e2) → t
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
    dot = lambda vec: (origins @ vec.T - np.einsum("ij,ij->i", v0, vec)) * inv
    u, v, t = dot(p), dot(a), dot(b)
    return (ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > eps)).any(1)


def sun_hours_fast(points, scene, period=sun.PERIOD):
    vecs, _ = sun.sun_vectors(**period)
    step = 1.0 / period["timestep"]
    hours = np.zeros(len(points["pts"]))
    for d in vecs:
        idx = np.where(points["normals"] @ d > 1e-6)[0]
        if len(idx):
            hours[idx[~blocked_fast(points["pts"][idx], d, scene.triangles)]] += step
    return hours


def courtyard_sun(heights, grid=2.0, fast=True):
    """% of courtyard area with ≥2 h direct sun, and area-weighted mean hours."""
    pts = massing.sample_points(heights, grid)
    m = pts["group"] == "courtyard"
    court = {"pts": pts["pts"][m], "normals": pts["normals"][m]}
    scene = massing.build_scene(heights)
    hours = sun_hours_fast(court, scene) if fast else sun.direct_sun_hours(court, scene)[0]
    a = pts["area"][m]
    return 100 * a[hours >= RULE_H].sum() / a.sum(), float((hours * a).sum() / a.sum())


def run_one(job):
    i, hs, grid = job
    heights = dict(zip(INPUTS, map(float, hs)))
    t = time.time()
    pct, mean = courtyard_sun(heights, grid)
    return [i, *[round(h, 2) for h in hs], round(pct, 2), round(mean, 3),
            round(massing.gfa(heights)), round(time.time() - t, 2)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=800)
    ap.add_argument("--grid", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()

    # the same seed always gives the same massings, so a crashed run can resume
    rng = np.random.default_rng(a.seed)
    H = rng.uniform(massing.H_MIN, massing.H_MAX, size=(a.n, 4))

    done = set()
    if CSV.exists():
        with CSV.open() as f:
            done = {int(r["id"]) for r in csv.DictReader(f)}
    jobs = [(i, H[i], a.grid) for i in range(a.n) if i not in done]
    print(f"{len(done)} rows already done, {len(jobs)} to run on {a.workers} workers")

    new = not CSV.exists()
    t0 = time.time()
    with CSV.open("a", newline="") as f, Pool(a.workers) as pool:
        w = csv.writer(f)
        if new:
            w.writerow(COLS)
        for k, row in enumerate(pool.imap_unordered(run_one, jobs), 1):
            w.writerow(row)
            f.flush()
            if k % 25 == 0 or k == len(jobs):
                el = time.time() - t0
                print(f"{k}/{len(jobs)}  {el / 60:.1f} min  (eta {el / k * (len(jobs) - k) / 60:.1f} min)", flush=True)
    print(f"done in {(time.time() - t0) / 60:.1f} min wall clock")


if __name__ == "__main__":
    main()
