"""The force estimator may see power. The intervention functions accept settings only."""
import math

DIAMETER_M = 0.2794
DENSITY = 1.225
SCALE = 10**9


def force_scale(rpm):
    return DENSITY * (rpm/60)**2 * DIAMETER_M**4


def controls(setting):
    return (setting.pitch-8)/2, (setting.rpm-4000)/1000, setting.j


def response_terms(setting):
    x, r, j = controls(setting)
    return (1, x, x*x, r, j, j*j, x*r, x*j, r*j)


def sensor_terms(setting, cp):
    x, r, _ = controls(setting)
    return (1, x, x*x, r, cp, cp*cp, x*cp, r*cp)


def predict(weights, terms):
    return math.fsum(a*b for a, b in zip(weights, terms, strict=True)) / SCALE


def pair(rows, regime):
    """Use only settings and line numbers for nearest-neighbor matching."""
    if regime == "static":
        targets, tolerance = (3000, 5000), 300
        def value(row):
            return row.setting.rpm
    elif regime == "wind":
        targets, tolerance = (250, 450), 40
        def value(row):
            return round(row.setting.j * 1000)
    else:
        raise ValueError("Unknown intervention")
    picked = []
    for target in targets:
        row = min(rows, key=lambda r: (abs(value(r)-target), value(r), r.line))
        if abs(value(row)-target) > tolerance:
            return None
        picked.append(row)
    return tuple(picked)
