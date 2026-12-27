"""Build a self-contained local explorer from the fitted grid and comparison results."""
import csv
import json

from research.learning.evidence import HERE, OUT


def review():
    rule = json.loads((HERE / "rule.json").read_text())
    if (OUT / "rule.json").read_bytes() != (HERE / "rule.json").read_bytes():
        raise ValueError("Local fit differs from frozen settings")
    data = {"rule": rule}
    for name in ("grid", "interactions", "scores", "pairs"):
        with (OUT / f"{name}.csv").open() as source:
            data[name] = list(csv.DictReader(source))
    html = (HERE / "review.html").read_text()
    path = OUT / "review.html"
    path.write_text(html.replace("__EVIDENCE__", json.dumps(data).replace("<", "\\u003c")))
    print(path)


if __name__ == "__main__":
    review()
