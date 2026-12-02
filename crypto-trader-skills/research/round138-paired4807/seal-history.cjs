const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const root=__dirname;
const hash=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const phases=['baseline','fork','entry','after','after-join'];
const files=Object.fromEntries(phases.map(p=>[p,fs.readFileSync(path.join(root,p+'.json'))]));
const runs=Object.fromEntries(phases.map(p=>[p,JSON.parse(files[p])]));
const base=runs.baseline;
const traceFields=['operations','orderCalls','logs','requests'];
const joinedFields=['Snapshots','RuntimeLogs','Finished','Time','Status','TaskStatus'];
assert.equal(base.orderCalls.length,46);
assert.equal(base.terminalSourceClock,base.end);
assert.deepEqual(base.ctxSurface.own,['scope','Join']);
assert.equal(base.joined.Orders,undefined);
assert.equal(runs.entry.orderCalls.length,42);
for(const key of ['operations','orderCalls','logs']){
  assert.notDeepEqual(runs.entry[key],base[key]);
  assert.deepEqual(runs.fork[key],base[key].slice(0,runs.fork[key].length));
}
assert.deepEqual(runs.fork.requests,base.requests);
for(const attempt of [...runs.entry.probeTrace,...runs.fork.probeTrace]){
  assert.equal(attempt.after-attempt.before,200);
  assert.equal(attempt.error,undefined);
}
for(const p of ['after','after-join']){
  const run=runs[p];
  for(const key of traceFields)assert.deepEqual(run[key],base[key]);
  for(const key of joinedFields)assert.deepEqual(run.joined[key],base.joined[key]);
  for(const attempt of run.probeTrace){
    assert.equal(attempt.after-attempt.before,0);
    assert.match(attempt.error,p==='after'?/^EOF$/:/^internal error: tick .* not available/);
  }
}
assert.equal(runs.fork.probeTrace.filter(attempt=>attempt.value?.[0]?.Status===1).length,4);
const report={round:138,id:4807,purpose:'Order-history API clock behavior in pinned FMZ offline dual-venue first-minute scope',
  engine_sha256:base.engine_sha256,source_sha256:base.code_sha256,feed_manifest_sha256:base.feed_manifest_sha256,
  start:base.start,end_exclusive:base.end,context_own_keys:base.ctxSurface.own,join_result_keys:Object.keys(base.joined),
  official_api:'https://www.fmz.com/syntax-guide/fun/trade/exchange.gethistoryorders',
  runs:Object.fromEntries(phases.map(p=>[p,{sha256:hash(files[p]),end_reason:runs[p].reason,source_clock:runs[p].terminalSourceClock,
    pre_join_clock:runs[p].beforeJoinClock,post_join_clock:runs[p].joinedClock,recorded_order_calls:runs[p].orderCalls.length,
    trace_equal_to_baseline:JSON.stringify(traceFields.map(k=>runs[p][k]))===JSON.stringify(traceFields.map(k=>base[k])),
    getters:runs[p].probeTrace}])),
  conclusion:'The working history and open-order getter calls each advance the virtual clock by 200 ms. After normal source EOF the getters supply no results. Join returns aggregate snapshots and runtime logs without a historical order array. The pinned VCtx wrapper hardcodes NetDelay:200; its history exchange wrapper has no query-level delay or read-only parameter.',
  results:[]};
fs.writeFileSync(path.join(root,'order-history-api-clock-r138.json'),JSON.stringify(report,null,2)+'\n');
console.log('Verified all five API phases');
