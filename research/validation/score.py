"""Score the unchanged predictions against withheld endpoints. All decisions use full precision."""
import argparse
import json
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from research.push.data import REVISION
from research.rigid.data import files, read_reference, prepare as verify_dev
from research.rigid.geometry import project
from research.validation.data import DEV, HERE, OUT, TEST, prepare, save
from research.validation.observe import NAMES, settings


def validate(db, episodes, digest, calibration):
    mismatches = db.execute("""
        SELECT count(*) FROM forecasts f FULL JOIN logs l USING (episode,frame,video_sha256)
        WHERE l.frame IS NULL OR f.time_ms IS DISTINCT FROM 100*f.frame
           OR f.model_sha256 IS DISTINCT FROM ? OR f.calibration_sha256 IS DISTINCT FROM ?
           OR f.revision IS DISTINCT FROM ?
    """, [digest, calibration, REVISION]).fetchone()[0]
    total, distinct_keys, clips = db.execute("""
        SELECT count(*), count(DISTINCT (episode,frame)), count(DISTINCT episode) FROM forecasts
    """).fetchone()
    if mismatches or total != distinct_keys or clips != len(episodes):
        raise ValueError("Invalid forecast provenance, duplicated key or broken clock")


def register(db, dev):
    _, digest, cal = settings()
    if dev:
        verify_dev("test")
        videos = {i: files(i)[0] for i in DEV}
        logs = {i: files(i)[1] for i in DEV}
    else:
        videos, logs = prepare("video"), prepare("logs")
    records = []
    for i, (path, _, log_hash) in logs.items():
        poses = read_reference(path, i)
        if not len(poses) or not np.isfinite(poses).all():
            raise ValueError(f"Missing or invalid log in {i}")
        uv = project(np.linalg.inv(cal.block), poses[:, :2])
        for t, (x, y, yaw, px, py) in enumerate(poses):
            records.append(dict(episode=i, frame=t, video_sha256=videos[i][2], log_sha256=log_hash,
                                ref_x=x, ref_y=y, ref_yaw=yaw, ref_tool_x=px, ref_tool_y=py,
                                log_x=uv[t, 0], log_y=uv[t, 1]))
    db.register("logs", {k: np.array([r[k] for r in records]) for k in records[0]})
    validate(db, logs, digest, cal.fingerprint)


def table(db, query):
    result = db.execute(query)
    names = [c[0] for c in result.description]
    return [dict(zip(names, r)) for r in result.fetchall()]


def comparisons(db):
    metrics = ", ".join(f"avg(length2({k}_dx-dx,{k}_dy-dy)) AS {k}_px" for k in NAMES)
    return table(db, f"""
        SELECT episode, target, count(*) AS n, {metrics}
        FROM evidence CROSS JOIN LATERAL (VALUES
            ('primary',visible_dx,visible_dy,true),
            ('stable',visible_dx,visible_dy,stable),
            ('visible',visible_dx,visible_dy,fitted_dx IS NOT NULL),
            ('rigid',fitted_dx,fitted_dy,fitted_dx IS NOT NULL),
            ('logged',logged_dx,logged_dy,fitted_dx IS NOT NULL)
        ) AS groupset(target,dx,dy,keep)
        WHERE eligibility='scored' AND keep GROUP BY episode,target ORDER BY target,episode
    """)


def decision(coverage, comparisons, episodes):
    primary = [r for r in comparisons if r["target"] == "primary"]
    possible = sum(r["possible"] for r in coverage)
    scored = sum(r["scored"] for r in coverage)
    fraction = scored/possible if possible else 0
    valid = (fraction >= .9 and [r["episode"] for r in primary] == list(episodes)
             and [r["episode"] for r in coverage] == list(episodes)
             and all(r["repeats"] == 0 and r["scored"] > 0 for r in coverage))
    report = dict(episodes=len(episodes), possible=possible, scored=scored, coverage=round(fraction,6),
                  repeated_paths=sum(r["repeats"] for r in coverage), decision="inconclusive")
    if not primary:
        return report
    values = {k: np.asarray([r[k+"_px"] for r in primary], dtype=float) for k in NAMES}
    if not all(np.isfinite(v).all() for v in values.values()):
        raise ValueError("Incomplete paired comparison")
    gains = values["current"]-values["history"]
    rng = np.random.Generator(np.random.PCG64(2026))
    low, high = np.quantile(rng.choice(gains, (20000,len(gains))).mean(axis=1), [.025,.975])
    better = all(values["history"].mean() < values[k].mean()
                 for k in ("block","hold","velocity","acceleration"))
    report.update(gain_px=round(float(gains.mean()),6), lower_px=round(float(low),6),
                  upper_px=round(float(high),6), wins=int((gains>0).sum()), beats_baselines=bool(better))
    if valid:
        report["decision"] = ("pass" if gains.mean() >= .10 and low > 0 and better
                              else "keep experimental")
    return report


def rounded(rows):
    return [{k: round(v, 6) if isinstance(v,float) else v for k,v in r.items()} for r in rows]


def score(dev=False):
    folder = OUT / ("dev" if dev else "test")
    with duckdb.connect() as db, tempfile.TemporaryDirectory(dir=folder) as tmp:
        db.execute("SET threads=1")
        db.execute("CREATE TEMP TABLE forecasts AS FROM read_parquet(?)",
                   [str(folder / "forecasts.parquet")])
        register(db, dev)
        db.execute((HERE / "score.sql").read_text())
        coverage = table(db, "FROM summary ORDER BY episode")
        errors = comparisons(db)
        verdict = decision(coverage, errors, DEV if dev else TEST)
        verdict["split"] = "development" if dev else "blind"
        if dev:
            verdict["decision"] = "development only"
        save("coverage", rounded(coverage), Path(tmp))
        if errors:
            save("scores", rounded(errors), Path(tmp))
        else:
            (Path(tmp)/"scores.csv").write_text("episode,target,n,"+",".join(k+"_px" for k in NAMES)+"\n")
        (Path(tmp)/"decision.json").write_text(json.dumps(verdict,indent=2)+"\n")
        db.execute("COPY (FROM evidence ORDER BY episode,frame) TO ? (FORMAT PARQUET)",
                   [str(Path(tmp)/"evidence.parquet")])
        for file in sorted(Path(tmp).iterdir()):
            file.replace(folder / file.name)
        print(verdict)
        for label in sorted({r["target"] for r in errors}):
            subset = [r for r in errors if r["target"] == label]
            print(label, len(subset), sum(r["n"] for r in subset),
                  {k: round(float(np.mean([r[k+"_px"] for r in subset])),5) for k in NAMES})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true")
    score(parser.parse_args().dev)
