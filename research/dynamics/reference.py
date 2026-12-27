"""Integer reference for differential testing of the Blood executable."""
from itertools import combinations


def divide(n, d):
    return (1 if n >= 0 else -1) * (abs(n) // d)


def step(scene, rule, limits, radius, divisor):
    """Return fresh state and event counts. A scene maps track to (point, velocity)."""
    speeds = {i: tuple(v if rule == "walls" or divisor == 0 else divide(v*(divisor-1), divisor)
                       for v in velocity) for i, (_, velocity) in scene.items()}
    impulses = {i: [] for i in scene}
    if rule == "coupled":
        for i, j in combinations(scene, 2):
            r = [a-b for a, b in zip(scene[i][0], scene[j][0])]
            d2 = sum(v*v for v in r)
            dot = sum(x*(a-b) for x, a, b in zip(r, speeds[i], speeds[j]))
            if 0 < d2 <= radius**2 and dot < 0:
                impulses[i].append((j, [-dot*x for x in r], d2))
                impulses[j].append((i, [dot*x for x in r], d2))
    state, events = {}, {}
    for i, (point, _) in scene.items():
        position, velocity, walls = [], [], 0
        for axis, (x, v, maximum) in enumerate(zip(point, speeds[i], limits)):
            for other, numerator, square in impulses[i]:
                weight = max(len(impulses[i]), len(impulses[other]))
                v += divide(numerator[axis], 2*square*weight)
            new = min(max(0, x + v), maximum)
            walls += new in (0, maximum)
            if (new == 0 and v < 0) or (new == maximum and v > 0):
                v = 0
            position.append(new)
            velocity.append(v)
        state[i] = tuple(position), tuple(velocity)
        events[i] = walls, len(impulses[i])
    return state, events


def expected(scenes, ticks, limits, radius, divisor):
    for key, points in scenes.items():
        branches = [("walls", 0), ("drag", 0), ("coupled", 0)]
        if len(points) > 1:
            branches.extend(("coupled", track) for track in points)
        for rule, brake in branches:
            state = {i: (p, (0, 0, 0) if i == brake else v) for i, (p, v) in points.items()}
            for tick in range(1, ticks+1):
                state, events = step(state, rule, limits, radius, divisor)
                for i, (p, v) in state.items():
                    yield (key, i, rule, brake, tick, *p, *v, *events[i])
