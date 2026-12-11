"""Secondary diagnostic. Train on held-out TRAIN edges, never on validation answers."""
import os
os.environ.setdefault("OMP_NUM_THREADS", "3")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import argparse
import csv
import gc
import json
import random
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, balanced_accuracy_score, log_loss

from blindfold import ROOT, encode, qqp


def features(rows, probes, n):
    # Disjoint sets over positive training labels only.
    root=list(range(n))
    size=[1]*n
    def find(a):
        while root[a]!=a:
            root[a]=root[root[a]]
            a=root[a]
        return a

    adj=[[] for _ in range(n)]
    yes=[0]*n
    for a,b,y,_ in rows:
        adj[a].append((b,y))
        adj[b].append((a,y))
        if y:
            yes[a]+=1
            yes[b]+=1
            x,z=find(a),find(b)
            if x!=z:
                if size[x]<size[z]:
                    x,z=z,x
                root[z]=x
                size[x]+=size[z]
    group=[find(i) for i in range(n)]
    degree=list(map(len,adj))
    neg=[0]*n
    pos=[0]*n
    neg_pairs=set()
    for a,b,y,_ in rows:
        x,z=group[a],group[b]
        if y:
            pos[x]+=1
        else:
            neg[x]+=1
            neg[z]+=1
            neg_pairs.add((min(x,z),max(x,z)))
    def describe(a):
        d=degree[a]
        x=group[a]
        neighbors=adj[a]
        return [d,yes[a],d-yes[a],yes[a]/max(d,1),size[x],pos[x],neg[x],
                pos[x]/size[x],neg[x]/size[x],int((x,x) in neg_pairs),
                sum(degree[c]==1 for c,_ in neighbors),
                max((degree[c] for c,_ in neighbors),default=0),
                sum(degree[c] for c,_ in neighbors)/max(d,1),
                sum(yes[c] for c,_ in neighbors)/max(d,1),
                sum(yes[c]>0 for c,_ in neighbors)]
    result=[]
    for a,b in probes:
        x,z=group[a],group[b]
        da,db=describe(a),describe(b)
        near=dict(adj[a])
        far=dict(adj[b])
        shared=near.keys() & far.keys()
        counts=[0,0,0]
        for c in shared:
            counts[near[c]+far[c]]+=1
        # Three training edges, grouped by number of negative labels.
        triple=[0]*4
        for c,v in near.items():
            if c==b:
                continue
            for e,y in adj[c]:
                if e in far and e!=a:
                    triple[3-v-y-far[e]]+=1
        f=[int(x==z and a!=b),int((min(x,z),max(x,z)) in neg_pairs),
           int(a==b),int(near.get(b,-1)),len(shared),*counts,*triple,
           len(shared)/max(1,len(near)+len(far)-len(shared))]
        for left,right in zip(da,db):
            f.extend((min(left,right),max(left,right),abs(left-right)))
        result.append(f)
    return np.asarray(result,dtype=np.float32)


def metrics(name,prob,truth):
    calls=(prob>=.5).astype(int)
    scores={"correct":int((calls==truth).sum()),
            "accuracy":float((calls==truth).mean()),
            "balanced_accuracy":float(balanced_accuracy_score(truth,calls)),
            "roc_auc":float(roc_auc_score(truth,prob)),
            "log_loss":float(log_loss(truth,prob))}
    print(name, scores,flush=True)
    return scores


def run(train,valid,count,folder):
    # Sampling, feature engineering and model training never see a validation label.
    probes=[(a,b) for a,b,_,_ in valid]
    order=list(range(len(train)))
    random.Random(42).shuffle(order)
    learn=[]
    labels=[]
    width=len(train)//9
    for i in range(3):
        block=set(order[i*width:(i+1)*width])
        edges=[r for j,r in enumerate(train) if j not in block]
        held=[r for j,r in enumerate(train) if j in block]
        print("Training fold",i+1,flush=True)
        learn.append(features(edges,[(a,b) for a,b,_,_ in held],count))
        labels.extend(y for _,_,y,_ in held)
        gc.collect()
    model=HistGradientBoostingClassifier(max_iter=150,max_leaf_nodes=20,
        learning_rate=.08,l2_regularization=2,random_state=42,early_stopping=False)
    model.fit(np.vstack(learn),labels)
    print("Scoring untouched validation probes",flush=True)
    full=features(train,probes,count)
    with (folder/"review.csv").open() as f:
        cuts={int(row["training_id"]) for row in csv.DictReader(f)}
    kept=[r for r in train if r[3] not in cuts]
    fixed=features(kept,probes,count)
    guesses={"before":model.predict_proba(full)[:,1],"after":model.predict_proba(fixed)[:,1]}
    with (folder/"extended.csv").open() as f:
        extended={int(row["training_id"]) for row in csv.DictReader(f)}
    safe=[r for r in train if r[3] not in extended]
    broad=features(safe,probes,count)
    guesses["extended"]=model.predict_proba(broad)[:,1]
    # A transparent rule using arbitrary positive chains and a single negative bridge.
    rules={}
    for name,matrix in (("before",full),("after",fixed),("extended",broad)):
        agree=matrix[:,0].astype(bool)
        disagree=matrix[:,1].astype(bool)
        covered=agree^disagree
        rules[name]=(covered,covered&agree)
    truth=np.asarray([y for _,_,y,_ in valid])
    report={name:metrics(name,p,truth) for name,p in guesses.items()}
    for name,(covered,pred) in rules.items():
        report[name]["chain_coverage"]=int(covered.sum())
        report[name]["chain_correct"]=int((pred==truth).sum())
        report[name]["chain_covered_correct"]=int((pred[covered]==truth[covered]).sum())
    report["train_positive_before"]=sum(r[2] for r in train)
    report["train_positive_after"]=sum(r[2] for r in kept)
    report["train_positive_extended"]=sum(r[2] for r in safe)
    with (folder/"stress_predictions.csv").open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["probe","before","after","extended","truth"])
        w.writerows(zip((r[3] for r in valid),guesses["before"],guesses["after"],guesses["extended"],truth))
    return report


def export(folder,report):
    chains=json.loads((folder/"chains.json").read_text())
    rows=[]
    for key,name in [("before","before"),("two_link","after"),("extended","extended")]:
        r=chains[key]
        rows.append(dict(pairs=r["exposed"],accuracy=report[name]["accuracy"],
                         kept=363846-r["removed"],positive=report["train_positive_"+name]))
    (ROOT/"docs"/"diagnostics.js").write_text("window.diagnostics = "+json.dumps(rows,indent=2)+";\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--data",type=Path,default=ROOT/".cache")
    p.add_argument("--export-web",action="store_true")
    args=p.parse_args()
    ids={}
    train,valid=[encode(qqp(args.data,s),ids) for s in ("train","validation")]
    count=len(ids)
    del ids
    report=run(train,valid,count,args.folder)
    (args.folder/"stress.json").write_text(json.dumps(report,indent=2))
    if args.export_web:
        export(args.folder,report)
    print(json.dumps(report,indent=2))
