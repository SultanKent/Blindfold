"""Audit two-edge shortcuts in labelled equivalence pairs with Relate by Neo4j."""
import argparse
import csv
import hashlib
import heapq
import json
import random
import tempfile
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import relate

ROOT = Path(__file__).resolve().parent
QUERY = (ROOT / "paths.cypher").read_text(encoding="utf-8")
CHECKSUMS = {
    "train": "4d6f02e643f7c36e9a4f7d4971a5ee9bd74063a319452fe6c87850c739774cd7",
    "validation": "efd86a539c412d74874ee451573d7bd142f56c47fe36de033b9f367d8bb0fa71",
}
MATCH = "MATCH (a:Question {id:p[0]}), (b:Question {id:p[1]}) "
TRAIN = MATCH + "CREATE (a)-[:TRAIN {y:p[2], idx:p[3]}]->(b)"
PROBE = MATCH + "CREATE (a)-[:PROBE {idx:p[2]}]->(b)"


def qqp(folder, split):
    import duckdb

    folder.mkdir(exist_ok=True, parents=True)
    path = folder / (split + ".parquet")
    if not path.exists():
        url = f"https://huggingface.co/datasets/nyu-mll/glue/resolve/main/qqp/{split}-00000-of-00001.parquet"
        with urllib.request.urlopen(url, timeout=90) as source:
            data = source.read()
        if hashlib.sha256(data).hexdigest() != CHECKSUMS[split]:
            raise ValueError("Unexpected download. Check the dataset revision.")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != CHECKSUMS[split]:
        raise ValueError(f"Unexpected checksum for {path}")
    return duckdb.execute(
        "SELECT question1,question2,label,idx FROM read_parquet(?) ORDER BY idx",
        [str(path)],
    ).fetchall()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [(r["a"], r["b"], int(r["label"]), i) for i, r in enumerate(csv.DictReader(f))]


def encode(rows, ids):
    result = []
    for a, b, label, idx in rows:
        if a is None or b is None or a == "" or b == "" or label not in (0, 1):
            raise ValueError(f"Invalid pair at row {idx}. Expected two values and label 0 or 1.")
        result.append((ids.setdefault(a, len(ids)), ids.setdefault(b, len(ids)), label, idx))
    return result


def insert(db, rows, expression):
    for pos in range(0, len(rows), 10000):
        db.execute("UNWIND $batch AS p " + expression, {"batch": rows[pos:pos + 10000]})


def graph(train, probes, path):
    # Each leg of a two-edge witness must touch a probe endpoint.
    ends = {q for a, b, i in probes for q in (a, b)}
    edges = [(a, b, y, i) for a, b, y, i in train if a != b and (a in ends or b in ends)]
    nodes = sorted(ends.union(q for a, b, y, i in edges for q in (a, b)))
    db = relate.connect(str(path))
    insert(db, nodes, "CREATE (:Question {id:p})")
    db.execute("CREATE INDEX question_id FOR (q:Question) ON (q.id)")
    insert(db, probes, PROBE)
    insert(db, edges, TRAIN)
    return db, edges, len(nodes)


def predict(paths):
    votes = defaultdict(set)
    for row in paths:
        votes[row["probe"]].add(row["guess"])
    # A conflict is an abstention. No validation label participates here.
    guesses = {i: next(iter(v)) for i, v in votes.items() if len(v) == 1}
    return guesses, len(votes) - len(guesses)


def score(guesses, truth):
    counts = Counter((guesses.get(i, 0), label) for i, label in truth.items())
    return {
        "covered": len(guesses),
        "covered_correct": sum(truth[i] == y for i, y in guesses.items()),
        "covered_always_yes": sum(truth[i] for i in guesses),
        "always_no": sum(y == 0 for y in truth.values()),
        "correct": counts[0, 0] + counts[1, 1],
        "tp": counts[1, 1], "tn": counts[0, 0],
        "fp": counts[1, 0], "fn": counts[0, 1],
    }


def repair(paths):
    # A vertex is a training row. An edge is a pair of rows that reveals a hint.
    links = defaultdict(set)
    for row in paths:
        j, k = row["left_id"], row["right_id"]
        links[j].add(k)
        links[k].add(j)
    heap = [(-len(neighbors), i) for i, neighbors in links.items()]
    heapq.heapify(heap)
    plan = []
    while heap:
        neg_degree, i = heapq.heappop(heap)
        if not links[i]:
            continue
        if -neg_degree != len(links[i]):
            heapq.heappush(heap, (-len(links[i]), i))
            continue
        plan.append(i)
        for j in links[i]:
            links[j].discard(i)
        links[i].clear()
    return plan, len(links)


def survival(paths, plan):
    # An individual path disappears when the first of its two rows is cut.
    rank = {i: n for n, i in enumerate(plan, 1)}
    last = len(plan) + 1
    losses = Counter(min(rank.get(p["left_id"], last), rank.get(p["right_id"], last)) for p in paths)
    remaining = [len(paths)]
    for n in range(1, last):
        remaining.append(remaining[-1] - losses[n])
    return remaining


def minimum_plan(train, probes, paths, folder, plan, time_limit):
    from optimize import solve
    chosen, lower, leaves, stats = solve(paths, time_limit)
    if len(chosen)>len(plan):
        chosen = sorted(plan)
    cuts = set(chosen)
    if lower > len(cuts):
        raise RuntimeError("Inconsistent optimizer bounds")
    # Validate independently against a new database, not just the solver.
    db, _, _ = graph([r for r in train if r[3] not in cuts], probes, folder / "optimized.rl")
    try:
        left = list(db.execute(QUERY))
    finally:
        db.close()
    if left:
        raise RuntimeError("Optimized plan failed Relate verification")
    evidence = defaultdict(list)
    for p in paths:
        for key in ("left_id", "right_id"):
            if p[key] in cuts:
                evidence[p[key]].append(p)
    with (folder/"review.csv").open("w", newline="", encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(["training_id","paths_touched","paths_restored_if_reinstated",
                    "example_probe","other_training_id","via"])
        for i in chosen:
            rows=evidence[i]
            unique=[p for p in rows if {p["left_id"],p["right_id"]} & cuts == {i}]
            p=(unique or rows)[0]
            other=p["right_id"] if p["left_id"]==i else p["left_id"]
            w.writerow([i,len(rows),len(unique),p["probe"],other,p["via"]])
    with (folder/"components.csv").open("w", newline="", encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(["component","vertices","edges","lower_bound","incumbent"])
        w.writerows(stats)
    return {"removed":len(chosen),"lower_bound":lower,"kept":len(train)-len(chosen),
            "remaining":len(left),"saved":len(plan)-len(chosen),
            "leaf_pairs":len(leaves),"components":len(stats),
            "proved":lower==len(chosen)}


def audit(train, validation, folder, optimize=False, time_limit=90):
    truth = {i: y for a, b, y, i in validation}
    probes = [(a, b, i) for a, b, y, i in validation]
    db, edges, node_count = graph(train, probes, folder / "before.rl")
    try:
        paths = [dict(row) for row in db.execute(QUERY)]
    finally:
        db.close()
    paths.sort(key=lambda p: (p["probe"], p["via"], p["left_id"], p["right_id"]))
    guesses, conflicts = predict(paths)
    plan, involved = repair(paths)
    cuts = set(plan)
    random_plan = random.Random(42).sample([r[3] for r in train], len(plan))
    implicated = sorted({p[k] for p in paths for k in ("left_id", "right_id")})
    informed_plan = random.Random(42).sample(implicated, len(plan))
    targeted = survival(paths, plan)
    random_curve = survival(paths, random_plan)
    remaining = [row for row in train if row[3] not in cuts]
    after, _, _ = graph(remaining, probes, folder / "after.rl")
    try:
        survivors = list(after.execute(QUERY))
    finally:
        after.close()
    if survivors or targeted[-1]:
        raise RuntimeError("Repair left a qualifying path. Inspect the graph.")
    result = {
        "training": len(train), "validation": len(validation),
        "nodes": node_count, "loaded_edges": len(edges),
        "paths": len(paths), "conflicts": conflicts,
        "involved": involved, "removed": len(plan), "verified_remaining": len(survivors),
        "random_remaining": random_curve[-1],
        "involved_random_remaining": survival(paths, informed_plan)[-1],
        "coverage_only_correct": score(dict.fromkeys(guesses, 1), truth)["correct"],
        **score(guesses, truth),
    }
    if optimize:
        result["optimized"] = minimum_plan(train, probes, paths, folder, plan, time_limit)
    with (folder / "witnesses.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames="probe a via b left_id right_id lhs rhs guess".split())
        writer.writeheader()
        writer.writerows(paths)
    with (folder / "quarantine.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["training_row_id", "paths_remaining"])
        writer.writerows(zip(plan, targeted[1:]))
    with (folder / "predictions.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["probe", "prediction", "used_fallback", "label"])
        for i, y in truth.items():
            writer.writerow([i, guesses.get(i, 0), int(i not in guesses), y])
    (folder / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result, targeted, random_curve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / ".cache", help="QQP cache directory")
    parser.add_argument("--out", type=Path, default=ROOT / "runs")
    parser.add_argument("--optimize", action="store_true", help="Bound the minimum using OR-Tools SCIP")
    parser.add_argument("--seconds", type=int, default=90, help="Time budget per residual component")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--qqp", action="store_true", help="Fetch or verify the GLUE QQP benchmark")
    source.add_argument("--csv", nargs=2, type=Path, metavar=("TRAIN", "VALIDATION"))
    parser.add_argument("--export-web", action="store_true", help="Refresh aggregated QQP demo data")
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("Use at least one second per component")
    if args.optimize:
        try:
            import ortools.linear_solver.pywraplp
        except ImportError:
            parser.error("Install requirements-optimize.txt first")
    if args.export_web and not args.qqp:
        parser.error("--export-web only applies to --qqp")
    ids = {}
    if args.qqp:
        train, validation = [encode(qqp(args.data, s), ids) for s in ("train", "validation")]
    else:
        files = args.csv or [ROOT / "example" / f"{name}.csv" for name in ("train", "validation")]
        train, validation = [encode(read_csv(file), ids) for file in files]
    if not train or not validation:
        parser.error("Both splits need at least one row.")
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="audit-", dir=args.out))
    result, targeted, random_curve = audit(train, validation, folder, args.optimize, args.seconds)
    if args.export_web:
        points = sorted(set(round(i * result["removed"] / 100) for i in range(101)))
        result["curve"] = [[i, targeted[i], random_curve[i]] for i in points]
        (ROOT / "docs" / "report.js").write_text(
            "window.audit = " + json.dumps(result, indent=2) + ";\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "curve"}, indent=2))
    print("Audit files:", folder)


if __name__ == "__main__":
    main()
