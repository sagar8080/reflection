"""Pair predictions cross the process boundary with no measured outcomes or power."""
import csv
from io import StringIO
from pathlib import Path
import subprocess
import tempfile

from research.interventions.data import ROOT
from research.interventions.model import controls, SCALE

ENGINE = ROOT / "kernel/build/response"
HEADER = "id,x,r0,j0,r1,j1,b0,bx,bxx,br,bj,bjj,bxr,bxj,brj"


def fixed(setting):
    values = controls(setting)
    integers = tuple(round(c*1000) for c in values)
    if any(abs(value-integer/1000) > 1e-12 for value, integer in zip(values, integers)):
        raise ValueError("Unsupported input precision")
    return integers


def oracle(setting, weights):
    x, r, j = fixed(setting)
    b, bx, bxx, br, bj, bjj, bxr, bxj, brj = weights
    return (b*10**6 + x*(1000*bx + x*bxx) + r*(1000*br + x*bxr)
            + j*(1000*bj + j*bjj + x*bxj + r*brj))


def simulate(cases):
    if not cases:
        return []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "pairs.csv"
        with path.open("w") as f:
            f.write(HEADER+"\n")
            writer = csv.writer(f, lineterminator="\n")
            for i, (a, b, weights) in enumerate(cases, 1):
                if a.pitch != b.pitch:
                    raise ValueError("Design changed across branches")
                writer.writerow((i, *fixed(a), *fixed(b)[1:], *weights))
        data = subprocess.check_output([str(ENGINE), str(path)], text=True)
    lines = csv.reader(StringIO(data))
    if next(lines) != ["id", "base", "changed"]:
        raise ValueError("Unexpected native header")
    result = []
    for i, ((a, b, weights), line) in enumerate(zip(cases, lines, strict=True), 1):
        key, base, changed = map(int, line)
        if (key, base, changed) != (i, oracle(a, weights), oracle(b, weights)):
            raise ValueError(f"Native response mismatch for pair {i}")
        result.append((base/(SCALE*10**6), changed/(SCALE*10**6)))
    return result
