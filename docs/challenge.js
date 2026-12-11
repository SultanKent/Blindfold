"use strict";
(() => {
  // Minimal component reproduced by looking up four probe IDs in witnesses.csv.
  const rows=[219994,312357,4065,330177,198531];
  const ends=[280283,247769,8008,280284,84900];
  const test=[39324,34996,32510,35830].map((i,k)=>[ends[k],ends[k+1],i]);
  const training=rows.map((id,i)=>[ends[i],8009,1,id]);
  const count=m=>rows.filter((_,i)=>m & (1<<i)).length;
  const surviving=m=>test.filter((_,i)=>!(m & (3<<i))).length;
  const chain=el('chain');
  let mask=0, generation=0;
  const btns=rows.map((row,i)=>{
    const btn=document.createElement('button');
    btn.innerHTML='<span>'+String.fromCharCode(65+i)+'</span><small>#'+row+'</small>';
    btn.onclick=()=>show(mask^(1<<i));
    chain.append(btn);
    if (i!==4) chain.append(document.createElement('div'));
    return btn;
  });
  async function show(m,reason='') {
    mask=m;
    const n=++generation;
    btns.forEach((btn,i)=>{
      btn.setAttribute('aria-pressed',String(!!(mask & (1<<i))));
      if (i<4) btn.nextElementSibling.classList.toggle('gone',!!(mask & (3<<i)));
    });
    const kept=rows.length-count(m);
    el('keptD').textContent=kept+' / 5';
    el('leftD').textContent=surviving(m)+' / 4';
    el('feedback').textContent=reason || (surviving(m) ?
      (mask?'A solid line still gives away an answer. Click a crossed row to restore it.':'Start by clicking any row. The purple lines are shortcuts.') :
      (kept===3?'Optimal. Two rows were enough to break all four shortcuts.':'All paths blocked. Can you keep one more row?'));
    el('duelMode').textContent='Checking this cut in Relate…';
    try {
      const result=await runGraph(training.filter((_,i)=>!(m & (1<<i))),test);
      if(n!==generation)return;
      el('leftD').textContent=result.paths.length+' / 4';
      el('duelMode').textContent=surviving(m)===result.paths.length?'Verified by Relate · QQP #8009':'Check failed · graph mismatch';
    } catch {
      if(n===generation)el('duelMode').textContent='Offline · calculated from four pairs';
    }
  }
  el('duelGreedy').onclick=()=>show(21,'Greedy picks C first on a tie, then E and A. It sets aside three rows. Can you do better?');
  el('duelReset').onclick=()=>show(0);
  el('duelSolve').onclick=()=>{
    const best=Array.from({length:32},(_,i)=>i).filter(m=>!surviving(m)).sort((a,b)=>count(a)-count(b))[0];
    show(best,'Checked 32 possibilities. B and D cover every line. The two outer lines share no row, so one cut could never work.');
  };
  show(0);
})();
