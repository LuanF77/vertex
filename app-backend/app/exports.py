import csv
import json
from collections import Counter

from xlsxwriter import Workbook

from .research import labels

FIELDS = "id title abstract doi publication_year cited_by_count topic authors institutions ClusterIndex ClusterName".split()


def records(db, names, c=None, sort=False, offset=0, limit=-1):
    query = """SELECT p.*,c FROM papers p JOIN selected USING(id)"""
    args = []
    if c is not None:
        query += " WHERE c=?"
        args.append(c)
    query += (
        " ORDER BY "
        + ("citations DESC,id" if sort else "c,p.rowid")
        + " LIMIT ? OFFSET ?"
    )
    for row in db.execute(query, (*args, limit, offset)):
        yield dict(zip(FIELDS, (*row, names[row[-1]]["name"])))


def safe(x):
    return (
        "'" + x
        if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@"))
        else x
    )


def export(db, path, ext, meta, c=None, names=None):
    similar = meta.get("relation") == "similarity"
    names = names or labels(db, meta["settings"]["keywords"])

    def rows():
        return records(db, names, c)

    def edges():
        return (
            db.execute(
                """SELECT source,target,weight FROM links JOIN selected a ON a.id=source
        JOIN selected b ON b.id=target WHERE a.c=? AND b.c=?""",
                (c, c),
            )
            if c is not None
            else db.execute("SELECT * FROM links")
        )

    if ext == "xlsx":
        with Workbook(
            str(path),
            {
                "constant_memory": True,
                "strings_to_formulas": False,
                "strings_to_urls": False,
            },
        ) as book:
            head = book.add_format(
                {"bold": True, "bg_color": "#17395B", "font_color": "white"}
            )
            sheet = book.add_worksheet("Summary")
            sheet.write_row(0, 0, ["Cluster", "Papers", "Keywords"], head)
            sheet.set_column(2, 2, 90)
            sheets = {}
            for i, group in enumerate(names):
                if c is not None and i != c:
                    continue
                code, _, terms = group["name"].partition(" - ")
                sheet.write_row(len(sheets) + 1, 0, [code, group["size"], terms])
                tab = book.add_worksheet(code)
                tab.freeze_panes(1, 1)
                tab.set_column(0, 3, 42)
                tab.write_row(0, 0, FIELDS, head)
                sheets[i] = tab
            index = Counter()
            for row in rows():
                k = row["ClusterIndex"]
                index[k] += 1
                sheets[k].write_row(index[k], 0, list(row.values()))
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        if ext == "csv":
            writer = csv.writer(f)
            writer.writerow(FIELDS)
            for row in rows():
                writer.writerow(map(safe, row.values()))
        elif ext == "txt":
            f.write("titles | abstracts\n")
            for row in rows():
                f.write(
                    " | ".join(
                        " ".join(row[k].split()).replace("|", "¦")
                        for k in ("title", "abstract")
                    )
                    + "\n"
                )
        elif ext == "xnet":
            ids = {r["id"]: i for i, r in enumerate(rows())}
            edge_type = "undirected" if similar else "directed"
            f.write(f"#XNET 1.0.0\n#vertices {len(ids)}\n#edges {edge_type}\n")
            for a, b, _ in edges():
                f.write(f"{ids[a]} {ids[b]}\n")
            if similar:
                f.write('#e "weight" f\n')
                for _, _, w in edges():
                    f.write(f"{w}\n")
            for key in FIELDS + ["label"]:
                numeric = key in ("cited_by_count", "ClusterIndex")
                f.write(f'#v "{key}" {"f" if numeric else "s"}\n')
                for row in rows():
                    val = row["title"] or row["id"] if key == "label" else row[key]
                    f.write(
                        (
                            str(val or 0)
                            if numeric
                            else json.dumps(str(val or ""), ensure_ascii=False)
                        )
                        + "\n"
                    )
        else:
            f.write(
                '{"directed":'
                + json.dumps(not similar)
                + ',"multigraph":false,"graph":'
            )
            json.dump(
                dict(
                    {k: v for k, v in meta.items() if v is not None},
                    **({"subset_index": c} if c is not None else {}),
                )
                if ext == "json"
                else {
                    "collection": meta["id"],
                    "relation": meta.get("relation", "citation"),
                },
                f,
            )
            f.write(',"nodes":[')
            for i, r in enumerate(rows()):
                if i:
                    f.write(",")
                if ext == "view":
                    r.pop("abstract")
                r["label"] = r["title"] or r["id"]
                json.dump(
                    {k: v for k, v in r.items() if v is not None}, f, ensure_ascii=False
                )
            f.write('],"links":[')
            for i, (a, b, w) in enumerate(edges()):
                if i:
                    f.write(",")
                json.dump(
                    dict(source=a, target=b, **({"weight": w} if similar else {})), f
                )
            f.write("]}")
