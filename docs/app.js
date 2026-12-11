"use strict";
const $ = id => document.getElementById(id);
const {questions, paths} = window.example;
const audit = window.audit;
const fmt = n => n.toLocaleString("en-US");
const off = new Set();
let current = 0, masked = true, serial = 0;
let live = new URLSearchParams(location.search).has("live") && location.hostname === "127.0.0.1";

function position(x,y) {
  return 'style="left:'+x+'%;top:'+y+'%"';
}
function node(id,x,y,mid) {
  return '<div class="node '+(mid?'mid':'')+'" '+position(x,y)+'><span>Q'+
    String(id).padStart(3,'0')+'</span>'+(masked?'<u></u>':questions[id])+'</div>';
}
function toggle(id) {
  if (off.has(id)) off.delete(id);
  else off.add(id);
  draw();
}
async function draw() {
  const n = ++serial;
  const rows = paths.filter(p => p.probe === current);
  const {a,b} = rows[0];
  const y = rows.length === 1 ? 71 : 50;
  let elements = node(a,17,y,false)+node(b,83,y,false);
  let lines = '<line x1="17" x2="83" y1="'+y+'" y2="'+y+'" stroke="#728184" stroke-dasharray="5 6"/>';
  elements += '<span class="tag" '+position(50,y)+'>SAME MEANING?</span>';
  rows.forEach((r,i) => {
    const h = i ? 85 : (rows.length === 1 ? 19 : 15);
    elements += node(r.via,50,h,true);
    for (const [id,v,x] of [[r.left_id,r.lhs,17],[r.right_id,r.rhs,83]]) {
      const cut = off.has(id);
      lines += '<line x1="'+x+'" x2="50" y1="'+y+'" y2="'+h+'" stroke="'+
        (cut?'#465054':v?'#c2fa72':'#b7a4ff')+'" '+(cut?'stroke-dasharray="3 7"':'')+'/>';
      const label = (cut?'Restore':'Cut')+' training row '+id;
      elements += '<button data-id="'+id+'" aria-label="'+label+'" title="'+label+'" class="edge '+
        (cut?'off':v?'':'diff')+'" '+position((50+x)/2,(y+h)/2)+'>'+
        (cut?'↺ RESTORE':(v?'= SAME':'≠ DIFFERENT')+' ×')+'</button>';
    }
  });
  $('map').innerHTML = '<svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">'+lines+'</svg>'+elements;
  $('mask').textContent = masked ? "Reveal words" : "Hide words";
  $('cut').textContent = off.size ? "Restore all links ↺" : "Cut a link ✂";
  $('hint').textContent = off.size ? 'Select a link to toggle it.' : 'Or click any label on a line.';
  let remaining = rows.filter(p => !off.has(p.left_id) && !off.has(p.right_id));
  if (!live && location.protocol !== 'file:') {
    try {
      const training = paths.flatMap(p => [[p.a,p.via,p.lhs,p.left_id],[p.via,p.b,p.rhs,p.right_id]]);
      const data = await runGraph(training.filter(r=>!off.has(r[3])), [[a,b,current]]);
      if (n !== serial) return;
      remaining = data.paths;
      $('mode').textContent = "Live Relate · WebAssembly · illustrative pairs";
    } catch {
      if (n !== serial) return;
      $('mode').textContent = "Offline · replaying Relate export";
    }
  } else if (live) {
    try {
      const res = await fetch('/api/paths?' + [...off].map(i=>'off='+i).join('&'));
      const data = await res.json();
      if (n !== serial) return;
      remaining = data.filter(p => p.probe === current);
      $('mode').textContent = "Live Relate query · illustrative pairs";
    } catch {
      if (n !== serial) return;
      live = false;
      $('mode').textContent = "Offline · replaying Relate export";
    }
  }
  const votes = new Set(remaining.map(p => p.guess));
  const [verdict, reason] = votes.size === 0 ?
    ["No path", "No complete chain connects the questions. The graph has to abstain. Restore a link to bring the evidence back."] :
    votes.size > 1 ? ["Conflict", "One chain says yes. The other says no. We abstain. Cut either path to see which vote survives."] :
    votes.has(1) ? ["Same", "Both questions match the same middle question. That gives us a “yes” without seeing the words."] :
    ["Different", "One question matches the middle one. The other differs from it. That gives us a “no”."];
  $('result').textContent = verdict;
  $('why').textContent = reason;
}
$('map').onclick = e => {
  const id = e.target.dataset.id;
  if (id !== undefined) {
    toggle(+id);
    $('map').querySelector('[data-id="'+id+'"]').focus({preventScroll:true});
  }
};
$('mask').onclick = () => { masked = !masked; draw(); };
$('cut').onclick = () => {
  if (off.size) off.clear();
  else off.add(paths.find(p=>p.probe === current).left_id);
  draw();
};
const tabs = [...$('cases').children];
tabs.forEach((btn,i)=>btn.onclick = () => {
  current = i;
  off.clear();
  tabs.forEach(t=>t.setAttribute('aria-pressed',String(t===btn)));
  draw();
});
draw();

$('acc').textContent = (100*audit.correct/audit.validation).toFixed(2)+'%';
const curve = audit.curve;
const end = curve.length-1;
const x = i => 900*curve[i][0]/audit.removed;
const y = n => 210-205*n/audit.paths;
const poly = (k,color) => '<polyline stroke="'+color+'" stroke-width="3" fill="none" points="'+
  curve.map((p,i)=>x(i)+','+y(p[k])).join(' ')+'"/>';
const frame = [5,55,105,155,210].map(t=>'<path d="M0 '+t+' H900" stroke="#343d40"/>').join('')+
  poly(1,'#c2fa72')+poly(2,'#b7a4ff');
let animation;
function chart(i) {
  const [removed, targeted, random] = curve[i];
  $('budget').value = i;
  $('budget').setAttribute("aria-valuetext",fmt(removed)+" rows set aside");
  $('removed').textContent = fmt(removed);
  $('target').textContent = fmt(targeted);
  $('random').textContent = fmt(random);
  $('kept').textContent = fmt(audit.training-removed)+' of '+fmt(audit.training)+' training rows kept';
  $('note').textContent = i===end ? 'Verified in a fresh Relate graph. Zero qualifying two-link shortcuts remain after setting aside 6.10% of the training rows.' : 'Drag to compare the paths left at the same budget. The purple line is one random draw.';
  $('finish').textContent = i===end ? "Reset ↺" : "Run repair →";
  $('chart').innerHTML = frame+'<rect x="'+x(i)+'" y="0" width="'+(900-x(i))+'" height="215" fill="#13191c" opacity=".73"/>'+
    '<path d="M'+x(i)+' 0 V215" stroke="#e5eaef" stroke-dasharray="4 4"/>'+
    [targeted,random].map((v,k)=>'<circle cx="'+x(i)+'" cy="'+y(v)+'" r="6" fill="'+(k?'#b7a4ff':'#c2fa72')+'"/>').join('');
}
$('budget').max = end;
$('budget').oninput = e => { clearInterval(animation); chart(+e.target.value); };
$('finish').onclick = () => {
  clearInterval(animation);
  let i = +$('budget').value;
  if (i===end) return chart(0);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return chart(end);
  animation = setInterval(()=>{ chart(++i); if (i===end) clearInterval(animation); },21);
};
chart(0);
const opt=audit.optimized;
if (!opt) $('optimum').hidden=true;
else {
  $('certState').textContent=opt.proved?'MINIMUM PROVED   /   VERIFIED IN RELATE':'BEST PLAN FOUND   /   VERIFIED IN RELATE';
  $('gain').textContent='+'+fmt(opt.saved);
  $('bound').textContent=fmt(opt.lower_bound);
  $('actual').textContent=fmt(opt.removed);
  $('verified').textContent=fmt(opt.remaining);
  $('certNote').textContent=fmt(opt.kept)+' training examples kept · '+(opt.kept*100/audit.training).toFixed(2)+'% of the original split';
}
