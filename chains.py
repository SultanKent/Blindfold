"""Audit unbounded equivalence chains and one-negative bridges.
Use a quotient graph to avoid enumerating exponentially many paths."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import relate
from blindfold import ROOT, encode, qqp, read_csv, insert, MATCH, PROBE
import tempfile


def verify_quotient(train,probes,cuts,path):
    """Independently contract remaining positive chains by DFS, then match
    probes inside one group or across a negative edge with Relate."""
    adj=defaultdict(list)
    for a,b,y,i in train:
        if y and i not in cuts and a!=b:
            adj[a].append(b)
            adj[b].append(a)
    group={}
    for start in adj:
        if start in group:
            continue
        group[start]=start
        stack=[start]
        while stack:
            for other in adj[stack.pop()]:
                if other not in group:
                    group[other]=start
                    stack.append(other)
    compressed=[(group.get(a,a),group.get(b,b),i) for a,b,i in probes]
    ids={j for a,b,_ in compressed for j in (a,b)}
    edges=[(group.get(a,a),group.get(b,b),i) for a,b,y,i in train
           if not y and i not in cuts and a!=b and group.get(a,a) in ids and group.get(b,b) in ids]
    db=relate.connect(str(path))
    try:
        insert(db,sorted(ids),"CREATE (:Question {id:p})")
        db.execute("CREATE INDEX question_id FOR (q:Question) ON (q.id)")
        insert(db,compressed,PROBE)
        insert(db,edges,MATCH+"CREATE (a)-[:NEG {idx:p[2]}]->(b)")
        same={r["id"] for r in db.execute("MATCH (a)-[p:PROBE]->(b) WHERE a.id=b.id RETURN p.idx AS id")}
        diff={r["id"] for r in db.execute("MATCH (a)-[p:PROBE]->(b), (a)-[:NEG]-(b) RETURN p.idx AS id")}
        return len(same|diff)
    finally:
        db.close()


def closure(train,probes,blocked=frozenset(),repair=False):
    # A probe is (a,b,idx), never a label. For each component remember
    # which original items may not be joined to any of its members.
    group={}
    members={}
    forbidden=defaultdict(set)
    cuts=set(blocked)
    if repair:
        for a,b,i in probes:
            if a==b:
                raise ValueError("A self-probe can never be split. Review it separately.")
            forbidden[a].add(b)
            forbidden[b].add(a)
    for a,b,y,i in train:
        if not y or i in cuts or a==b:
            continue
        x,z=group.get(a,a),group.get(b,b)
        if x==z:
            continue
        first=members.get(x,{x})
        second=members.get(z,{z})
        if len(first)<len(second):
            x,z,first,second=z,x,second,first
        if repair and not second.isdisjoint(forbidden[x]):
            cuts.add(i)
            continue
        first.update(second)
        members[x]=first
        members.pop(z,None)
        group[x]=x
        for j in second:
            group[j]=x
        if repair:
            forbidden[x].update(forbidden.pop(z,set()))
    compressed=[(group.get(a,a),group.get(b,b),i) for a,b,i in probes]
    same={i for a,b,i in compressed if a==b}
    constraints=defaultdict(list)
    for a,b,i in compressed:
        constraints[min(a,b),max(a,b)].append(i)
    different=set()
    for a,b,y,i in train:
        if y or i in cuts or a==b:
            continue
        x,z=group.get(a,a),group.get(b,b)
        pair=min(x,z),max(x,z)
        if pair in constraints:
            if repair:
                cuts.add(i)
            else:
                different.update(constraints[pair])
    return same,different,cuts,group


def measure(train,probes,cuts):
    same,diff,_,_=closure(train,probes,cuts)
    return {"removed":len(cuts),"same_only":len(same-diff),
            "different_only":len(diff-same),"conflicts":len(diff&same),
            "exposed":len(same|diff)}


def audit_chains(train,probes,base):
    report={"before":measure(train,probes,set()),"two_link":measure(train,probes,base)}
    _,_,cuts,_=closure(train,probes,base,True)
    report["extended"]=measure(train,probes,cuts)
    if report["extended"]["exposed"]:
        raise RuntimeError("Residual chain found")
    return report,cuts


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--data",type=Path,default=ROOT/".cache")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--qqp",action="store_true")
    group.add_argument("--csv",type=Path,nargs=2)
    args=parser.parse_args()
    ids={}
    if args.qqp:
        train,valid=[encode(qqp(args.data,s),ids) for s in ("train","validation")]
    else:
        files=args.csv or [ROOT/"example"/f for f in ("train.csv","validation.csv")]
        train,valid=[encode(read_csv(f),ids) for f in files]
    probes=[(a,b,i) for a,b,_,i in valid]
    with (args.folder/"review.csv").open() as f:
        base={int(r["training_id"]) for r in csv.DictReader(f)}
    report,cuts=audit_chains(train,probes,base)
    checkdir=Path(tempfile.mkdtemp(prefix="chain-check-",dir=args.folder))
    for key,selected in (("two_link",base),("extended",cuts)):
        verified=verify_quotient(train,probes,selected,checkdir/(key+".rl"))
        if verified!=report[key]["exposed"]:
            raise RuntimeError("Relate quotient and Python chain counts disagree")
        report[key]["verified"]=verified
    with (args.folder/"extended.csv").open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["training_id","stage"])
        w.writerows((i,"short" if i in base else "extended") for i in sorted(cuts))
    (args.folder/"chains.json").write_text(json.dumps(report,indent=2))
    print(report)
