"""Independent sanity check using a Python adjacency index, not Cypher."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from blindfold import encode, qqp, read_csv


def check(folder, train, valid):
    adj = defaultdict(lambda:defaultdict(list))
    for a,b,y,i in train:
        if a!=b:
            adj[a][b].append((y,i))
            adj[b][a].append((y,i))
    expected=set()
    for a,b,_,probe in valid:
        for c in adj[a].keys() & adj[b].keys():
            for l,x in adj[a][c]:
                for r,z in adj[b][c]:
                    if x!=z and (l or r):
                        expected.add((probe,a,c,b,x,z,l,r,l*r))
    def rows(name):
        with (folder/name).open(encoding="utf-8") as f:
            yield from csv.DictReader(f)
    actual=[tuple(map(int,r.values())) for r in rows("witnesses.csv")]
    if len(actual)!=len(expected) or set(actual)!=expected:
        raise ValueError("Witnesses do not match the independent traversal")
    r=json.loads((folder/"report.json").read_text())
    if r["paths"]!=len(expected):
        raise ValueError("Incorrect path count")
    for name,key,field in [("quarantine.csv","training_row_id",r),("review.csv","training_id",r.get("optimized"))]:
        if field is None:
            continue
        table=list(rows(name))
        cut={int(row[key]) for row in table}
        if not (len(cut)==len(table)==field["removed"]) or not cut.issubset({t[3] for t in train}):
            raise ValueError("Incorrect cut size or row IDs")
        restored=defaultdict(int)
        for path in expected:
            hit=set(path[4:6]) & cut
            if not hit:
                raise ValueError("Uncovered path")
            if len(hit)==1:
                restored[hit.pop()]+=1
        if key=="training_id":
            for item in table:
                n=restored[int(item[key])]
                if int(item["paths_restored_if_reinstated"])!=n or (field["proved"] and not n):
                    raise ValueError("Restoration explanation failed")
        print(name, len(cut), "rows set aside, all paths covered")
    print("Independent traversal reproduced",len(expected),"paths.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--data",type=Path,default=Path(__file__).parent/".cache")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--qqp",action="store_true")
    group.add_argument("--csv",type=Path,nargs=2)
    args=parser.parse_args()
    ids={}
    if args.qqp:
        splits=[encode(qqp(args.data,k),ids) for k in ("train","validation")]
    else:
        files=args.csv or [Path(__file__).parent/"example"/f for f in ["train.csv","validation.csv"]]
        splits=[encode(read_csv(f),ids) for f in files]
    check(args.folder,*splits)
