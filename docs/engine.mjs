// The worker receives integer IDs only, never text or validation answers.
import init, {RelateDb} from "./vendor/relate/relate.js";
const match = "MATCH (a:Question {id:p[0]}), (b:Question {id:p[1]}) ";
const query = `MATCH (a:Question)-[t:PROBE]->(b:Question),
      (a)-[x:TRAIN]-(c:Question)-[z:TRAIN]-(b)
WHERE x.y + z.y > 0
RETURN t.idx AS probe, a.id AS a, c.id AS via, b.id AS b,
       x.idx AS left_id, z.idx AS right_id, x.y AS lhs, z.y AS rhs,
       x.y * z.y AS guess`;
export async function boot(bytes) {
  await init(bytes ? {module_or_path:bytes} : undefined);
}
function search(train, probes) {
  const db = new RelateDb();
  function run(sql, batch) {
    const r = JSON.parse(db.execute(sql,batch ? JSON.stringify({batch}) : null));
    if (r.error) throw Error(JSON.stringify(r.error));
    return r.rows;
  }
  try {
    const nodes = [...new Set([...train,...probes].flatMap(r=>r.slice(0,2)))];
    run("UNWIND $batch AS p CREATE (:Question {id:p})",nodes);
    run("CREATE INDEX question_id FOR (q:Question) ON (q.id)");
    run("UNWIND $batch AS p "+match+"CREATE (a)-[:PROBE {idx:p[2]}]->(b)",probes);
    if (train.length) run("UNWIND $batch AS p "+match+"CREATE (a)-[:TRAIN {y:p[2],idx:p[3]}]->(b)",train);
    return run(query).sort((a,b)=>a.probe-b.probe || a.via-b.via || a.left_id-b.left_id || a.right_id-b.right_id);
  } finally { db.free(); }
}
export function inspect(train, probes, repair) {
  train=train.filter(([a,b])=>a!==b);
  const paths = search(train,probes);
  if (!repair) return {paths};
  const links = new Map(train.map(r=>[r[3],new Set()]));
  for (const {left_id:a,right_id:b} of paths) {
    links.get(a).add(b);
    links.get(b).add(a);
  }
  const removed = new Set();
  for (;;) {
    let best, degree=0;
    for (const [id,adj] of links) {
      if (adj.size>degree) { degree=adj.size; best=id; }
    }
    if (!degree) break;
    removed.add(best);
    for (const id of links.get(best)) links.get(id).delete(best);
    links.delete(best);
  }
  const greedy=[...removed];
  // Branch on an uncovered edge. Every cover must contain an endpoint.
  // A disjoint matching gives a valid lower bound at each node.
  const pairs=[...new Map(paths.map(r=>{
    const e=[r.left_id,r.right_id].sort((a,b)=>a-b);
    return [e.join('/'),e];
  })).values()];
  let best=greedy, budget=24000, proved=true;
  function visit(edges,selected) {
    if (!edges.length) {
      if (selected.length<best.length) best=selected;
      return;
    }
    if (--budget<0) { proved=false; return; }
    const used=new Set(), degree=new Map();
    for (const [a,b] of edges) {
      if (!used.has(a) && !used.has(b)) { used.add(a);used.add(b); }
      if (selected.length+used.size/2>=best.length) return;
      for (const i of [a,b]) degree.set(i,(degree.get(i)||0)+1);
    }
    let pivot=edges[0][0];
    for (const [id,d] of degree) if (d>degree.get(pivot)) pivot=id;
    visit(edges.filter(e=>!e.includes(pivot)),[...selected,pivot]);
    const adjacent=new Set(edges.filter(e=>e.includes(pivot)).flat());
    adjacent.delete(pivot);
    if (selected.length+adjacent.size<best.length) {
      visit(edges.filter(([a,b])=>!adjacent.has(a)&&!adjacent.has(b)),[...selected,...adjacent]);
    }
  }
  if (pairs.length>900) proved=false;
  else visit(pairs,[]);
  const chosen=new Set(best);
  const survivors=search(train.filter(r=>!chosen.has(r[3])),probes);
  if (survivors.length) throw Error("Verification failed");
  return {paths,removed:best,greedy,proved,remaining:survivors.length};
}
