"""Replay unmasked prefixes and check the exported geometry with scalar arithmetic."""
from math import atan2, cos, dist, hypot, sin

import duckdb

from research.push.data import frames
from research.rigid.data import OUT, TEST, prepare
from research.rigid.geometry import EDGES
from research.rigid.observe import extract
from research.rigid.track import estimate, load


def close(a, b):
    if not abs(a-b) <= 1e-7:
        raise ValueError(f"Mismatch {a} vs {b}")


def check_geometry(r, cal):
    s = cal.shape
    c, d = cos(r["yaw"]), sin(r["yaw"])

    def back(name):
        dx = r[name+"_x"]-r["x"]
        dy = r[name+"_y"]-r["y"]
        return c*dx+d*dy, c*dy-d*dx

    for name, x in [("left", -s.half_bar), ("right", s.half_bar)]:
        close(dist(back(name), (x, (s.top+s.shoulder)/2)), 0)
    close(dist(back("stem"), (0, s.foot)), 0)
    if r["tool_x"] is None:
        if r["clearance"] is not None:
            raise ValueError("Missing tip with clearance")
        return
    x, y = back("tool")
    inside = (abs(x) < s.half_bar and s.shoulder < y < s.top or
              abs(x) < s.half_stem and s.foot < y <= s.shoulder)
    vertices = s.polygon().tolist()
    distances = []
    for i, (a, b) in enumerate(zip(vertices, vertices[1:]+vertices[:1])):
        # Each local edge is axis aligned, so clamp each coordinate separately.
        q = [sorted([u, v, w])[1] for u, v, w in zip(a, b, (x, y))]
        distances.append(dist(q, (x, y)))
        if r["edge"] == EDGES[i]:
            close(dist(q, (r["local_x"], r["local_y"])), 0)
            close(dist(q, back("contact")), 0)
            close(dist(a, q)/dist(a, b), r["edge_t"])
    gap = min(distances)*(-1 if inside else 1)
    close(gap, r["clearance"]+cal.radius)
    close(hypot(r["nx"], r["ny"]), 1)
    for axis in ("x", "y"):
        close(r["contact_"+axis]+gap*r["n"+axis], r["tool_"+axis])


def audit():
    prepare("test", video_only=True)
    cal = load()
    checked = replayed = total = 0
    with duckdb.connect() as db:
        for episode in TEST:
            query = db.execute("FROM read_parquet(?) WHERE episode=? ORDER BY frame",
                               [str(OUT / "poses.parquet"), episode])
            fields = [c[0] for c in query.description]
            rows = [dict(zip(fields, row)) for row in query.fetchall()]
            previous, segment = None, -1
            for t, r in enumerate(rows):
                total += 1
                if r["frame"] != t or r["time_ms"] != t*100 or r["calibration_sha256"] != cal.fingerprint:
                    raise ValueError("Evidence mismatch")
                if r["status"] != "tracked":
                    if any(r[k] is not None for k in ("x", "yaw", "omega", "stem_x", "clearance", "segment")):
                        raise ValueError("Unsupported pose")
                    previous = None
                    continue
                check_geometry(r, cal)
                checked += 1
                if previous is None:
                    segment += 1
                    close(r["yaw_unwrapped"], r["yaw"])
                    if any(r[k] is not None for k in ("vx", "vy", "omega")):
                        raise ValueError("Motion across a gap")
                else:
                    for axis in ("x", "y"):
                        close((r[axis]-previous[axis])*10, r["v"+axis])
                    a = r["yaw"]-previous["yaw"]
                    turn = atan2(sin(a), cos(a))
                    close(turn*10, r["omega"])
                    close(turn+previous["yaw_unwrapped"], r["yaw_unwrapped"])
                close(segment, r["segment"])
                previous = r

            # Never generate a mask branch. Stop halfway through each video.
            prior = None
            for t, frame in frames(episode):
                if t >= len(rows)//2:
                    break
                prior, quality = estimate(extract(frame.to_ndarray(format="rgb24")), cal, prior)
                if quality["status"] != rows[t]["status"]:
                    raise ValueError("Status changed on prefix")
                if prior is not None:
                    for k, v in zip(("x", "y", "yaw"), prior):
                        close(rows[t][k], v)
                replayed += 1
    print(total, "frames,", checked, "poses,", replayed, "frames replayed without mask branches")


if __name__ == "__main__":
    audit()
