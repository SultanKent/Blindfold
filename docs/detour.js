"use strict";
(() => {
  const models=window.diagnostics;
  const r=el("routes");
  const buttons=[...r.querySelectorAll("button")];
  function choose(k){
    buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===k)));
    r.dataset.phase=k;
    const row=models[k];
    el('exposed').textContent=fmt(row.pairs);
    el('stressScore').textContent=(100*row.accuracy).toFixed(2)+'%';
    el('retained').textContent=fmt(row.kept);
    el('balance').textContent=(row.positive*100/row.kept).toFixed(2)+'% of the remaining training pairs are labeled “same”.';
    el('explain').textContent=[
      'Two routes lead to the same prediction. Every link shown is labeled “same” in the training data.',
      'The short route is gone. Three links still connect the questions. This happens even after the minimum two-link repair.',
      'Both routes are broken. The longer-chain check finds no remaining connection of this kind. Frequency and other patterns can still help a classifier.'
    ][k];
  }
  buttons.forEach((b,k)=>b.onclick=()=>choose(k));
  choose(0);
})();
