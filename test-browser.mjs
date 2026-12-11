// Run the actual browser engine under Node, without a DOM.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {boot, inspect} from './docs/engine.mjs';

await boot(fs.readFileSync(new URL('./docs/vendor/relate/relate_bg.wasm',import.meta.url)));
const data = JSON.parse(fs.readFileSync(new URL('./docs/example.js',import.meta.url),'utf8').split(' = ')[1].trim().slice(0,-1));
const train = data.paths.flatMap(p=>[[p.a,p.via,p.lhs,p.left_id],[p.via,p.b,p.rhs,p.right_id]]);
const probes = [[0,2,0],[3,5,1],[6,8,2],[2,3,3]];
for (let mask=0;mask<256;mask++) {
  const active = i => (mask & (1<<i)) === 0;
  const rows = train.filter(r=>active(r[3]));
  const report = inspect(rows,probes,true);
  assert.deepEqual(report.paths,data.paths.filter(p=>active(p.left_id)&&active(p.right_id)));
  assert.equal(report.remaining,0);
  assert.equal(report.proved,true);
  assert.equal(report.removed.length,report.paths.length);
}
const testRows=[219994,312357,4065,330177,198531];
const ids=[280283,247769,8008,280284,84900];
const demo=inspect(testRows.map((id,i)=>[ids[i],8009,1,id]).sort((a,b)=>a[3]-b[3]),
  [39324,34996,32510,35830].map((v,i)=>[ids[i],ids[i+1],v]),true);
assert.equal(demo.proved,true);
assert.equal(demo.greedy.length,3);
assert.deepEqual(demo.removed.sort((a,b)=>a-b),[312357,330177]);
console.log('All 256 link combinations match Python and pass repair verification.');
