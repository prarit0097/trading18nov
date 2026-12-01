const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { createHash } = require('node:crypto');
const assert = require('node:assert/strict');
const sha = (x) => createHash('sha256').update(x).digest('hex');
const tag = process.argv[2];
assert.ok(/^intent-(first|repeat|july-(ETH|BTC))4406\.json$/.test(tag));
const out = path.join(__dirname, tag);
process.on('uncaughtException', (e) => {
  fs.writeFileSync(out + '.error.txt', String(e.stack || e));
  process.exitCode = 1;
});
const variant = tag.match(/july-(ETH|BTC)/);
const archive = variant ? 'intent-job-july-' + variant[1] + '4406.json.gz' : 'intent-job4406.json.gz';
const raw = fs.readFileSync(path.join(__dirname, archive));
const job = JSON.parse(gunzipSync(raw));
assert.equal(sha(job.source), job.provenance.js_sha256);
const cfg = job.provenance.defaults;
const stop = Symbol('scope finished');
let tick = 0;
const swaps = [], directions = [null, null], orders = [], logCounts = [0,0],
  positionReads = [0,0], tickerReads = [0,0], sleeps = [];
const truncate = (x,d) => Math.trunc(x*10**d) / 10**d;
function capture(id, method, limit, quantity) {
  assert.equal(directions[id], method.toLowerCase());
  assert.equal(quantity, id === 0 ? 10 : 1);
  orders.push({tick, id, method, command: directions[id], limit, quantity});
  return null;
}
const exchanges = job.pairs.map((_,i) => ({
  SetContractType(s) { assert.equal(s, 'swap'); swaps.push(i); },
  GetPosition() { positionReads[i] += 1; return []; },
  Go(method) {
    assert.equal(method,'GetTicker');
    tickerReads[i] += 1;
    const quote = job.polls[tick][i+1];
    assert.ok(quote[0] <= job.polls[tick][0]);
    return { wait(timeout) {
      assert.equal(timeout, 2000);
      assert.deepEqual(tickerReads,[tick+1,tick+1]);
      return {Buy:Number(quote[1]),Sell:Number(quote[2])};
    } };
  },
  SetDirection(direction) { assert.ok(['buy','sell'].includes(direction)); directions[i] = direction; },
  Sell(p,q) { return capture(i,'Sell',p,q); },
  Buy(p,q) { return capture(i,'Buy',p,q); },
}));
const context = {
  ...cfg, exchanges, _C: (fn) => fn(), _N: truncate, Log() { logCounts[0] += 1; },
  LogStatus() { logCounts[1] += 1; },
  Sleep(ms) {
    assert.equal(ms,700);
    sleeps.push(tick);
    tick += 1;
    if (tick === job.polls.length) throw stop;
  }
};
try {
  vm.runInNewContext(job.source + '\nmain()',context,{
    filename:'author-4406.js',timeout:30000,contextCodeGeneration:{strings:false,wasm:false}
  });
  assert.fail('Source must reach historical end.');
} catch(e) { if (e !== stop) throw e; }
assert.deepEqual(swaps,[0,1]);
assert.deepEqual(positionReads,[tick+1,tick+1]);
assert.deepEqual(tickerReads,[tick,tick]);
assert.equal(orders.length % 2,0);
fs.writeFileSync(out, JSON.stringify({
  job_sha256:sha(raw), source_sha256:sha(job.source), host_sha256:sha(fs.readFileSync(__filename)),
  polls:tick, positionReads, tickerReads, swaps, orders, logCounts
})+'\n');
