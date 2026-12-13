"""Mede a construção a partir de páginas sintéticas. Rode em um processo novo por tamanho."""

import argparse
import json
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from app.research import build

parser = argparse.ArgumentParser()
parser.add_argument("size", type=int)
args = parser.parse_args()
with (
    tempfile.TemporaryDirectory() as folder,
    closing(sqlite3.connect(Path(folder) / "papers.db")) as db,
):
    pages = []
    for start in range(0, args.size, 100):
        path = Path(folder) / f"{start}.jsonl"
        with path.open("w") as f:
            for k in range(start, min(start + 100, args.size)):
                f.write(
                    json.dumps(
                        dict(
                            id=f"W{k}",
                            title="Synthetic record",
                            abstract_inverted_index={"sample": [0]},
                            referenced_works=[f"W{k - i}" for i in (1, 2, 3) if k >= i],
                        )
                    )
                    + "\n"
                )
        pages.append(path)
    t = time.perf_counter()
    g = build(db, pages)
    elapsed = time.perf_counter() - t
    assert g.vcount() == args.size and g.ecount() == sum(
        max(0, args.size - i) for i in (1, 2, 3)
    )
    print(
        g.vcount(),
        g.ecount(),
        round(elapsed, 3),
        sum(p.stat().st_size for p in Path(folder).iterdir()),
        end=" ",
    )
    try:
        import resource

        print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    except ImportError:
        print("-")
