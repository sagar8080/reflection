"""Append-only, per-sequence reconstruction. One call commits one complete frame."""
from dataclasses import dataclass
from hashlib import sha256
import json


@dataclass(frozen=True, order=True)
class Observation:
    track: int
    xyz: tuple[int, int, int]
    separation: int  # distance between stereo rays in the same spatial unit


@dataclass(frozen=True)
class State:
    track: int
    status: str
    last_frame: int
    point: tuple[int, int, int] | None
    delta: tuple[int, int, int] | None
    separation: int | None


@dataclass(frozen=True)
class Snapshot:
    frame: int
    version: str
    parent: str | None
    states: tuple[State, ...]


class Timeline:
    def __init__(self, source, fps, lifetime):
        if fps <= 0 or lifetime < 0:
            raise ValueError("Invalid clock or track lifetime")
        self.settings = ("world-v1", source, fps, lifetime)
        self.lifetime = lifetime
        self.previous = None
        self.retired = set()

    def append(self, frame, observations):
        prior = self.previous
        if frame != (prior.frame + 1 if prior else 1):
            raise ValueError("Commit every frame once, including empty frames")
        incoming = {}
        for obs in observations:
            if obs.track in incoming or obs.track in self.retired:
                raise ValueError("Duplicate or retired track")
            if (type(obs.xyz) is not tuple or len(obs.xyz) != 3
                    or any(type(v) is not int for v in (obs.track, *obs.xyz, obs.separation))
                    or obs.track <= 0 or obs.separation < 0):
                raise ValueError("Expected a positive ID, integer XYZ and nonnegative separation")
            incoming[obs.track] = obs
        old = {s.track: s for s in prior.states if s.status != "expired"} if prior else {}
        states = []
        events = []
        for key in sorted(old.keys() | incoming.keys()):
            prev, obs = old.get(key), incoming.get(key)
            if obs is None:
                status = "expired" if frame - prev.last_frame > self.lifetime else "missing"
                states.append(State(key, status, prev.last_frame, None, None, None))
                continue
            events.append((key, obs.xyz, obs.separation))
            delta = None
            status = "new" if prev is None else "returned"
            if prev and prev.point is not None:
                status = "observed"
                delta = tuple(b - a for a, b in zip(prev.point, obs.xyz))
            states.append(State(key, status, frame, obs.xyz, delta, obs.separation))
        parent = prior.version if prior else None
        payload = json.dumps((self.settings, parent, frame, events), separators=(",", ":"))
        version = sha256(payload.encode()).hexdigest()
        self.retired.update(s.track for s in states if s.status == "expired")
        self.previous = Snapshot(frame, version, parent, tuple(states))
        return self.previous
