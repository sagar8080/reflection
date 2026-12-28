"""Load pinned UIUC wind tunnel sweeps. Keep the two design groups separate."""
from dataclasses import dataclass
import math
from pathlib import Path
import re

from research.droid.data import ROOT, ensure_file

HERE = Path(__file__).parent
OUT = ROOT / "runs/interventions"
DATA = ROOT / "local-data/tunnel"
BASE = "https://m-selig.ae.illinois.edu/props/volume-1/data"
PITCHES = {"train": (5.5, 8, 10), "test": (7, 8.5)}


@dataclass(frozen=True)
class Setting:
    pitch: float
    rpm: int
    j: float


@dataclass(frozen=True)
class Reading:
    setting: Setting
    ct: float
    cp: float
    line: int


def parse(name, text):
    match = re.fullmatch(r"apce_11x([0-9.]+)_(?:static_[a-z]+\d+|[a-z]+\d+_(\d+))\.txt", name)
    if not match:
        raise ValueError("Unexpected UIUC file")
    pitch, speed = match.groups()
    lines = text.splitlines()
    columns = ["J", "CT", "CP", "eta"] if speed else ["RPM", "CT", "CP"]
    if not lines or lines[0].split() != columns:
        raise ValueError(f"Unexpected header in {name}")
    readings = []
    for i, line in enumerate(lines[1:], 2):
        fields = line.split()
        if not fields:
            continue
        if len(fields) != len(columns):
            raise ValueError(f"Malformed row {name}:{i}")
        # Never load efficiency as a feature. It contains the answer.
        u, ct, cp = map(float, fields[:3])
        if not all(map(math.isfinite, (u, ct, cp))) or (not speed and not u.is_integer()):
            raise ValueError(f"Invalid measurement {name}:{i}")
        setting = Setting(float(pitch), int(speed or u), u if speed else 0.0)
        if setting.rpm <= 0:
            raise ValueError("Expected positive rotational speed")
        readings.append(Reading(setting, ct, cp, i))
    if len(readings) < 2:
        raise ValueError(f"Empty or incomplete sweep {name}")
    return readings


def load(split, fetch=False):
    sweeps = {}
    digests = set()
    for entry in (HERE / f"{split}.sha256").read_text().splitlines():
        digest, name = entry.split()
        if name != Path(name).name or name in sweeps or digest in digests:
            raise ValueError("Duplicate or invalid source")
        path = DATA / name
        if not path.exists() and not fetch:
            raise FileNotFoundError(f"Missing {name}. Run with --fetch to populate {DATA}")
        ensure_file(path, f"{BASE}/{name}", digest, fetch)
        rows = parse(name, path.read_text())
        if rows[0].setting.pitch not in PITCHES[split]:
            raise ValueError(f"Design belongs to another split: {name}")
        sweeps[name] = rows
        digests.add(digest)
    for regime in ("static", "wind"):
        pitches = {rows[0].setting.pitch for name, rows in sweeps.items()
                   if ("_static_" in name) == (regime == "static")}
        if pitches != set(PITCHES[split]):
            raise ValueError("Incomplete design groups")
    return sweeps
