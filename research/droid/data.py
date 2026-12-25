"""Pin the four public files used by the DROID 100 experiment. No automatic downloads."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

REVISION = "87301a2d2e99340e2010c9ef0f1d8e780b08aaf9"
URL = f"https://huggingface.co/datasets/lerobot/droid_100/resolve/{REVISION}"
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "local-data/droid"
FILES = {
    "info.json": ("meta/info.json",
                  "6718973f1f5a5ca76cfdfdddafc177da83636d1a38e50aedca37c090991d5d78"),
    "data.parquet": ("data/chunk-000/file-000.parquet",
                     "8ce5831e998d9e9b1d743fe42f91dbb654e4172069354de50aa0de874b3bebc8"),
    "episodes.parquet": ("meta/episodes/chunk-000/file-000.parquet",
                         "a22cd872be7140555b7f8dfa6c34ff64642b0308d933c9aa658a89b69746fbbb"),
    "wrist.mp4": ("videos/observation.images.wrist_image_left/chunk-000/file-000.mp4",
                  "ca8e4e013dbfd46b5a6c89df299aa806385e1ccd7733d88057a331085ab663bf"),
}


def verify(path, expected):
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected SHA-256 for {path}")


def ensure_file(path, url, expected, fetch):
    if path.exists():
        verify(path, expected)
    elif fetch:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
            subprocess.run(["curl", "-fsSL", "--retry", "2", url], stdout=tmp, check=True)
            verify(Path(tmp.name), expected)
            path.hardlink_to(tmp.name)
    else:
        raise FileNotFoundError(f"Missing {path}. Use --fetch with data.py (DROID 100),"
                                " alerts.py (warnings) or spatial.py (two exterior views).")


def prepare(fetch=False):
    for name, (remote, expected) in FILES.items():
        ensure_file(DATA / name, f"{URL}/{remote}", expected, fetch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing files into local-data/droid")
    prepare(parser.parse_args().fetch)
    print(f"Verified {len(FILES)} files at {REVISION}")
