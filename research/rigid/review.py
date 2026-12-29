"""Offline replay of the retained frames, poses and same-frame visibility controls."""
import json

import duckdb
import numpy as np

from research.push.review import stills
from research.rigid.data import HERE, OUT, TEST, prepare
from research.rigid.track import load


def review():
    prepare("test", video_only=True)
    cal = load()
    clips = {i: [] for i in TEST}
    with duckdb.connect() as db:
        result = db.execute("""
            SELECT episode, frame, calibration_sha256, status, x, y, yaw, omega, ref_x, ref_y,
                   ref_yaw, yaw_error, tool_x, tool_y, edge, tied, clearance, contact_x, contact_y,
                   nx, ny, side, cut, covered_status, covered_x, covered_y, covered_yaw,
                   rigid_shift, centroid_shift, area, covered_area, centroid_x, centroid_y,
                   covered_centroid_x, covered_centroid_y, shared_x, shared_y, shared_gap
            FROM read_parquet(?) ORDER BY episode,frame
        """, [str(OUT / "comparison.parquet")])
        fields = [c[0] for c in result.description]
        for values in result.fetchall():
            row = dict(zip(fields, values))
            clip = clips[row.pop("episode")]
            if row.pop("frame") != len(clip) or row.pop("calibration_sha256") != cal.fingerprint:
                raise ValueError("Frame or calibration mismatch")
            clip.append({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
        result = db.execute("""
            SELECT episode, frame, start, side, cut, status, x, y, yaw, shift, yaw_shift
            FROM read_parquet(?) ORDER BY episode,frame
        """, [str(OUT / "sustained.parquet")])
        fields = [c[0] for c in result.description]
        for values in result.fetchall():
            row = dict(zip(fields, values))
            clips[row.pop("episode")][int(row.pop("frame"))]["trial"] = row
    for episode, clip in clips.items():
        if stills(episode, OUT) != len(clip):
            raise ValueError("Incomplete preview")
    data = dict(clips=clips, polygon=cal.shape.polygon().tolist(), anchors=cal.shape.anchors().tolist(),
                radius=cal.radius, inverse=np.linalg.inv(cal.block).tolist())
    page = (HERE / "review.html").read_text()
    path = OUT / "review.html"
    path.write_text(page.replace("__DATA__", json.dumps(data, allow_nan=False, separators=(",", ":"))))
    print(path)


if __name__ == "__main__":
    review()
