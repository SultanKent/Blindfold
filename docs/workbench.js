"use strict";
let engine, seq=0;
const pending = new Map();
function runGraph(train,probes,repair=false) {
  return new Promise((resolve,reject)=>{
    if (!engine) {
      engine = new Worker('worker.mjs',{type:'module'});
      engine.onmessage = ({data:{id,result,error}})=>{
        const item = pending.get(id);
        if (item) {
          clearTimeout(item.timer);
          pending.delete(id);
          if (error) item.reject(Error(error));
          else item.resolve(result);
        }
      };
      engine.onerror = () => {
        for (const item of pending.values()) {
          clearTimeout(item.timer);
          item.reject(Error("Browser database unavailable"));
        }
        pending.clear();
        engine.terminate();
        engine=null;
      };
    }
    const id = ++seq;
    pending.set(id,{resolve,reject,timer:setTimeout(()=>{
      pending.delete(id);
      reject(Error("Relate timed out. Retry with fewer rows."));
    },30000)});
    engine.postMessage({train,probes,repair,id});
  });
}

function parsePairs(raw, training, ids) {
  function id(s) {
    if (!ids.has(s)) ids.set(s,ids.size);
    return ids.get(s);
  }
  if (raw.length>50000) throw Error("Use the CLI for files above 50,000 characters.");
  const lines = raw.replace(/^\uFEFF/,"").split(/\r?\n/).filter(s=>s.trim());
  if (lines[0] === (training?'a,b,label':'a,b')) lines.shift();
  const limit=training?150:40;
  if (!lines.length || lines.length>limit) throw Error('Enter 1 to '+limit+' '+(training?'training':'test')+' rows.');
  return lines.map((line,i)=>{
    const cols=[];
    let cell='', inside=false;
    for (let j=0;j<line.length;j++) {
      const c=line[j];
      if (inside && c==='"' && line[j+1]==='"') { cell+='"'; j++; }
      else if (c==='"') inside=!inside;
      else if (!inside && c===',') {cols.push(cell);cell='';}
      else cell+=c;
    }
    cols.push(cell);
    if (inside || cols.length!==(training?3:2) || !cols[0] || !cols[1] ||
      (training && !['0','1'].includes(cols[2]))) throw Error((training?'Training':'Test')+' row '+(i+1)+' needs '+(training?'a,b,0 or a,b,1':'a,b')+'. Quote fields containing commas.');
    return [id(cols[0]),id(cols[1]),...(training?[+cols[2]]:[]),i];
  });
}

const el=id=>document.getElementById(id);
let revision=0;
function invalidate(){
  revision++;
  el('findings').hidden=true;
  el('status').textContent="Ready to run locally";
}
for (const field of ['training','probes']) el(field).oninput=invalidate;
el('sample').onclick=()=>{
  for (const field of ['training','probes']) el(field).value=el(field).defaultValue;
  invalidate();
};
el('run').onclick=async()=>{
  invalidate();
  const v=revision;
  el('run').disabled=true;
  try {
    const ids=new Map();
    const train=parsePairs(el('training').value,true,ids);
    const probes=parsePairs(el('probes').value,false,ids);
    const names=[...ids.keys()];
    el('status').textContent="Running Cypher twice…";
    const {paths,removed,remaining,greedy,proved}=await runGraph(train,probes,true);
    if (v!==revision) return;
    el('status').textContent='Verified in a second graph · '+remaining+' paths left';
    el('numbers').textContent=paths.length+' paths found  /  '+removed.length+' of '+train.length+' rows set aside  ·  '+(proved?'Minimum proved':'Best plan found within search limit');
    el('rows').replaceChildren();
    for (const [a,b,i] of probes) {
      const matches=paths.filter(p=>p.probe===i);
      const votes=new Set(matches.map(p=>p.guess));
      const verdict=votes.size>1?'Conflict':votes.size===0?'No path':votes.has(1)?'Same':'Different';
      const item=document.createElement('details');
      const title=document.createElement('summary');
      title.textContent=verdict+'   ·   '+names[a]+'  /  '+names[b]+'   ('+matches.length+')';
      item.append(title);
      for (const p of matches.slice(0,12)) {
        const line=document.createElement('p');
        line.textContent='Rows '+(p.left_id+1)+' & '+(p.right_id+1)+'   ·   '+names[a]+(p.lhs?' = ':' ≠ ')+names[p.via]+(p.rhs?' = ':' ≠ ')+names[b];
        item.append(line);
      }
      if (!matches.length) item.append('No qualifying two-link chain.');
      if (matches.length>12) item.append('Showing the first 12 paths. Download the report for all paths.');
      item.open=i===0;
      el('rows').append(item);
    }
    el('plan').textContent=removed.length?'Review training rows (counting from 1) '+removed.map(x=>x+1).join(', ')+'. Greedy would remove '+greedy.length+'.':'No rows need to be set aside for this check.';
    el('changes').replaceChildren();
    const selected=new Set(removed);
    for (const i of removed) {
      const reason=document.createElement('p');
      const restored=paths.filter(p=>(p.left_id===i && !selected.has(p.right_id)) || (p.right_id===i && !selected.has(p.left_id))).length;
      reason.textContent='Row '+(i+1)+' · '+names[train[i][0]]+' / '+names[train[i][1]]+' · restoring this row brings back '+restored+' path(s)';
      el('changes').append(reason);
    }
    el('clean').onclick=()=>{
      const csvCell=s=>'"'+s.replaceAll('"','""')+'"';
      const lines=train.filter(r=>!selected.has(r[3])).map(([a,b,y])=>[csvCell(names[a]),csvCell(names[b]),y].join(','));
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([['a,b,label',...lines].join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
      a.download='filtered-training.csv';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1500);
    };
    el('save').onclick=()=>{
      const data={indexing:'zero-based, excluding headers',paths,removed,remaining,greedy,proved};
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      a.download='blindfold-report.json';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1500);
    };
    el('findings').hidden=false;
  } catch(e) {
    if (v===revision) el('status').textContent=e.message;
  } finally {
    el('run').disabled=false;
  }
};
