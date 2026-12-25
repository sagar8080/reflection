"""Small, intentionally readable reference for the Reflection process contract."""
import argparse
import copy
import csv
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/packing/orders.csv"
HEADER = ("branch", "t_s", "kind", "order_id", "station")


@dataclass
class State:
    future: deque
    waiting: deque = field(default_factory=deque)
    busy: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    stations: int = 1


def load(path):
    with open(path, encoding="utf-8", newline="") as src:
        data = csv.reader(src)
        if next(data, None) != ["order_id", "arrive_s", "service_s"]:
            raise ValueError("expected order_id,arrive_s,service_s")
        jobs, seen = [], set()
        for key, at, duration in data:
            if not key.isascii() or not key.isalnum() or key in seen:
                raise ValueError("order IDs must be unique ASCII letters or digits")
            at, duration = int(at), int(duration)
            if at < 0 or duration <= 0:
                raise ValueError("invalid arrival or service time")
            seen.add(key)
            jobs.append((at, key, duration))
    return State(deque(sorted(jobs)))


def advance(s, until=None, wake=None):
    """Process all events strictly before until. A capacity change can wake the queue."""
    while s.future or s.busy or s.waiting:
        times = [end for end, _ in s.busy.values()]
        if s.future:
            times.append(s.future[0][0])
        if wake is not None:
            times.append(wake)
        t = min(times)
        if until is not None and t >= until:
            return
        if t == wake:
            wake = None
        for station, (end, key) in sorted(s.busy.items()):
            if end == t:
                del s.busy[station]
                s.history.append((t, "finish", key, station))
        while s.future and s.future[0][0] == t:
            _, key, duration = s.future.popleft()
            s.waiting.append((key, duration))
            s.history.append((t, "arrive", key, ""))
        for station in range(1, s.stations + 1):
            if s.waiting and station not in s.busy:
                key, duration = s.waiting.popleft()
                s.history.append((t, "start", key, station))
                s.busy[station] = (t + duration, key)


def simulate(path=DEMO, fork=4):
    if fork < 0:
        raise ValueError("fork time must be nonnegative")
    original = load(path)
    advance(original, until=fork)
    for branch, count in (("baseline", 1), ("extra", 2)):
        world = copy.deepcopy(original)
        world.stations = count
        advance(world, wake=fork)
        for entry in world.history:
            yield (branch, *entry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("orders", nargs="?", type=Path, default=DEMO)
    parser.add_argument("fork_s", nargs="?", type=int, default=4)
    args = parser.parse_args()
    try:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(simulate(args.orders, args.fork_s))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
