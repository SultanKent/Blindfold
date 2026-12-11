"""Decompose a vertex cover into independent components. Keep a feasible upper
bound and a certified lower bound even when the search budget is exhausted."""
from collections import defaultdict
from heapq import heapify, heappop, heappush
from math import ceil


def neighbors(paths):
    adj = defaultdict(set)
    for p in paths:
        a,b = p["left_id"],p["right_id"]
        if a==b:
            raise ValueError("Expected distinct training rows")
        adj[a].add(b)
        adj[b].add(a)
    return dict(adj)


def components(adj):
    unvisited = set(adj)
    for start in sorted(adj):
        if start not in unvisited:
            continue
        unvisited.remove(start)
        stack=[start]
        group=[]
        while stack:
            a=stack.pop()
            group.append(a)
            for b in adj[a]:
                if b in unvisited:
                    stack.append(b)
                    unvisited.remove(b)
        yield sorted(group)


def peel(adj):
    # A leaf needs itself or its sole neighbor. Swapping the leaf for
    # the neighbor never increases cost and can cover additional edges.
    todo = [a for a in adj if len(adj[a])==1]
    heapify(todo)
    forced=[]
    while todo:
        leaf=heappop(todo)
        if len(adj[leaf])!=1:
            continue
        center=next(iter(adj[leaf]))
        forced.append((leaf,center))
        for a in adj[center]:
            adj[a].remove(center)
            if len(adj[a])==1:
                heappush(todo,a)
        adj[center].clear()
    return forced


def fold(adj):
    """Reduce vertices with one or two neighbors and record inverse operations."""
    todo = [(len(adj[a]),a) for a in adj if 0<len(adj[a])<=2]
    heapify(todo)
    stack=[]
    virtual=-1
    while todo:
        degree,a=heappop(todo)
        if a not in adj or len(adj[a])!=degree:
            continue
        sides=sorted(adj[a])
        cluster={a,*sides}
        boundary=set().union(*(adj[i] for i in cluster))-cluster
        merge=degree==2 and sides[0] not in adj[sides[1]]
        # For adjacent neighbors choose both. Otherwise an optimum takes
        # either a alone or both neighbors, represented by a virtual row.
        for i in cluster:
            for j in adj[i]-cluster:
                adj[j].remove(i)
            del adj[i]
        if merge:
            adj[virtual]=boundary
            for j in boundary:
                adj[j].add(virtual)
            stack.append((a,sides,virtual))
            boundary=boundary|{virtual}
            virtual-=1
        else:
            stack.append((a,sides,None))
        for j in boundary:
            if 0<len(adj[j])<=2:
                heappush(todo,(len(adj[j]),j))
    return stack


def solve(paths, limit=30, log=None):
    from ortools.linear_solver import pywraplp
    adj=neighbors(paths)
    leaves=peel(adj)
    cuts={center for _,center in leaves}
    lower=len(cuts)
    stack=fold(adj)
    adj={a:v for a,v in adj.items() if v}
    stats=[]
    for group in sorted(components(adj), key=len, reverse=True):
        edges=[(a,b) for a in group for b in sorted(adj[a]) if a<b]
        model=pywraplp.Solver.CreateSolver("SCIP")
        model.SetTimeLimit(int(1000*limit))
        x={i:model.BoolVar(str(i)) for i in group}
        for a,b in edges:
            model.Add(x[a]+x[b]>=1)
        model.Minimize(sum(x.values()))
        status=model.Solve()
        if status not in (model.FEASIBLE,model.OPTIMAL):
            chosen=group
            bound=0
        else:
            chosen=[i for i in group if x[i].solution_value()>.5]
            bound=max(0,ceil(model.Objective().BestBound()-1e-5))
        lower+=bound
        cuts.update(chosen)
        stats.append((group[0],len(group),len(edges),bound,len(chosen)))
        if log and len(group)>=80:
            log(stats[-1])
    for a,sides,merged in reversed(stack):
        if merged is None:
            lower+=len(sides)
            cuts.update(sides)
        else:
            lower+=1
            if merged in cuts:
                cuts.remove(merged)
                cuts.update(sides)
            else:
                cuts.add(a)
    cutset=set(cuts)
    assert all(p["left_id"] in cutset or p["right_id"] in cutset for p in paths)
    return sorted(cuts), lower, leaves, stats
