"""Pinned inputs. Fetch only the requested stage, with no outcome-based sampling."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.droid.data import ROOT, ensure_file
from research.push.data import path, sources
from research.rigid.data import BASE, DATA, files, TEST as DEV

HERE = Path(__file__).parent
OUT = ROOT / "runs/validation"
TEST = range(80, 120)
EXTERNAL = "c18522f538bf7fd7a347a724fb961cb5ba56bf46"
LEWAM = f"https://huggingface.co/datasets/LeWAM/lewam_eval_pusht_diffusion_wide/resolve/{EXTERNAL}"


def manifest(source):
    pairs = [line.split() for line in (HERE / (source+".sha256")).read_text().splitlines()]
    result = {name: digest for digest, name in pairs}
    if len(result) != len(pairs) or len(set(result.values())) != len(pairs):
        raise ValueError("Duplicate input")
    return result


def inputs(stage):
    new = manifest("dobot")
    old = [*sources("train").values(), *sources("test").values(), *(files(i)[0][2] for i in DEV)]
    if len(set(old)) != 112 or set(old).intersection(new.values()):
        raise ValueError("Repeated video")
    if stage == "external":
        entries = manifest("lewam")
        root = ROOT / "local-data/lewam"
        return {name: (root / name, LEWAM+"/"+name, digest) for name, digest in entries.items()}
    if stage not in ("video", "logs"):
        raise ValueError(stage)
    result = {}
    for i in TEST:
        if stage == "video":
            name = f"videos/observation.images.top/chunk-000/file-{i:03}.mp4"
            dest = path(i)
        else:
            name = f"data/chunk-000/file-{i:03}.parquet"
            dest = DATA / Path(name).name
        result[i] = (dest, BASE+"/"+name, new[name])
    return result


def prepare(stage, fetch=False):
    def check(item):
        dest, url, digest = item
        if not fetch and not dest.exists():
            raise FileNotFoundError(f"Run python3 -m research.validation.data {stage} --fetch")
        ensure_file(dest, url, digest, fetch)

    tasks = inputs(stage)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check, tasks.values()))
    return tasks


def save(name, rows, folder=OUT):
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / (name+".csv")).open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["video", "logs", "external"])
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(len(prepare(args.stage, args.fetch)), "verified files")
