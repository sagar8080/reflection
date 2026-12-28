"""Reconstruct every local estimate from source CSVs with separate clock and math checks."""
from hashlib import sha256
import json

import duckdb
import numpy as np
from scipy.integrate import cumulative_trapezoid

from research.forces.data import HERE, OUT, DATA, REVISION, TRAIN, TEST, prepare


def audit(db):
    raw = (HERE / "calibration.json").read_bytes()
    fit = json.loads(raw)
    results = db.execute("""
        SELECT trial, frame, time_ms, available_ms, plate_index, sacrum_raw, sacrum_smooth,
               front_raw, front_smooth, accel, force_n, loaded, matched_n, delayed_n,
               "full", eligible, model, lagged, motion, revision, calibration_sha256, raw_only
        FROM estimates ORDER BY trial, frame
    """).fetchnumpy()
    if (set(results["trial"]) != {TRAIN, TEST} or set(results["revision"]) != {REVISION}
            or set(results["calibration_sha256"]) != {sha256(raw).hexdigest()}):
        raise ValueError("Wrong evidence or calibration")
    for trial in (TRAIN, TEST):
        selected = results["trial"] == trial

        def check(name, expected):
            actual = results[name][selected]
            if actual.dtype.kind == "f":
                np.testing.assert_allclose(np.ma.filled(actual, np.nan), expected, rtol=0, atol=1e-7)
            else:
                np.testing.assert_array_equal(actual, expected)

        frames, rear, front = np.asarray(db.execute("""
            SELECT source_frame, max(z_m) FILTER(marker='SACR'),
                   avg(z_m) FILTER(marker IN ('LASI','RASI'))
            FROM read_csv(?) WHERE trial_id=? GROUP BY 1 ORDER BY 1
        """, [str(DATA / "markers.csv"), trial]).fetchall()).T
        force = db.execute("""
            SELECT grf_z_n FROM read_csv(?) WHERE trial_id=? ORDER BY sample_index
        """, [str(DATA / "forces.csv"), trial]).fetchnumpy()["grf_z_n"]
        centers = np.arange(10, len(frames)-10)
        check("frame", frames[centers])
        check("time_ms", centers*4)
        check("available_ms", centers*4+40)
        check("plate_index", centers*6)
        check("force_n", force[centers*6])
        check("loaded", force[centers*6] >= 20)

        # Fit quadratics directly rather than reusing the derivative kernel.
        def derivative(samples):
            matrix = np.vander(np.linspace(-0.04, 0.04, 21), 3)
            return np.array([2*np.linalg.lstsq(matrix, samples[i-10:i+11], rcond=None)[0][0]
                             for i in centers])

        for name, z in (("sacrum", rear), ("front", front)):
            check(name+"_raw", np.diff(z, n=2)[centers-1] / 0.004**2)
            check(name+"_smooth", derivative(z))
        a, b = derivative(rear), derivative(front)
        # Both frozen smooth noise thresholds are below the 3 m/s² floor.
        check("motion", np.where((a>3) & (b>3), "up", np.where((a<-3) & (b<-3), "down", "unresolved")))
        raw_threshold = max(3, 3*fit["scatter_m"]["sacrum"]*np.sqrt(6)/0.004**2)
        check("raw_only", (np.abs(np.diff(rear, n=2)[centers-1]/0.004**2)>raw_threshold) & (np.abs(a)<=3))
        check("accel", (a+b)/2)
        position = force
        for _ in range(2):
            position = cumulative_trapezoid(position, dx=1/1500, initial=0)
        matched = derivative(position[::6])
        lagged = np.r_[np.full(25, np.nan), matched[:-25]]
        full = np.array([force[i-60:i+61].min() >= 20 for i in centers*6])
        eligible = full & (centers >= 35)
        check("matched_n", matched)
        check("delayed_n", lagged)
        check("full", full)
        check("eligible", eligible)
        for key, values in (("model", matched), ("lagged", lagged)):
            check(key, np.where(eligible, fit["gain"]*values-9.81, np.nan))
        indices = centers[eligible]
        groups = np.split(indices, np.where(np.diff(indices) > 1)[0]+1) if len(indices) else []
        impulses = db.execute("""
            SELECT centers, duration_ms, impulse_ns, force_dv_mps, optical_dv_mps
            FROM read_csv(?) WHERE trial=? ORDER BY event
        """, [str(OUT / "impulses.csv"), trial]).fetchall()
        for group, actual in zip(groups, impulses, strict=True):
            start, end = group[0], group[-1]
            duration = (end-start)/250
            impulse = np.trapezoid(force[6*start:6*end+1], dx=1/1500)
            optical = np.trapezoid((a+b)[group-10]/2, dx=1/250)
            np.testing.assert_allclose(actual, [len(group), duration*1000, impulse,
                                       fit["gain"]*impulse-9.81*duration, optical], rtol=0, atol=1e-6)
    return len(results["frame"])


if __name__ == "__main__":
    prepare()
    with duckdb.connect() as db:
        db.execute("CREATE TEMP TABLE estimates AS FROM read_parquet(?)", [str(OUT / "windows.parquet")])
        print(f"{audit(db)} sensor windows verified")
        db.execute("UPDATE estimates SET plate_index=plate_index+1 WHERE rowid=0")
        try:
            audit(db)
        except AssertionError:
            print("Rejected an offset of one plate sample")
        else:
            raise AssertionError("Missed timestamp corruption")
