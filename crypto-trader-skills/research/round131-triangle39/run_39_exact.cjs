const assert = require('node:assert/strict');
const fs = require('node:fs');
const {createHash} = require('node:crypto');
const vm = require('node:vm');

const [sourcePath, tickPath, outputPath] = process.argv.slice(2);
const hash = value => createHash('sha256').update(value).digest('hex');
const original = fs.readFileSync(sourcePath);
assert.equal(hash(original), '256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f');
const code = original.toString('utf8').match(/[\x60]{3}\s*javascript\r?\n([\s\S]+?)\r?\n[\x60]{3}/)[1];
assert.equal(hash(code), '4c2936af9f24c6ab6402eefb7bc1bbf15707cbc1fb142fd460646c1e0c521da9');
const bytes = fs.readFileSync(tickPath);
const input = JSON.parse(bytes);
const start = Date.parse('2025-10-10T21:14:00Z');
const stop = Date.parse('2025-10-10T21:30:00Z');
assert.deepEqual(input.markets,['Bybit ETH/BTC','Gate ETH/USDT','Gate BTC/USDT']);
const ticks = input.rows;
assert.equal(stop - start, 16 * 60000);
assert.equal(ticks.length, (stop - start) / 500);

const pairs = ['ETH_BTC','ETH_USDT','BTC_USDT'];
const direct = {BTC:0.5, ETH:1};
const shared = {BTC:0.5, ETH:1, USDT:5000};
const budget = [direct, shared, shared];
const dispatches = [0,0,0];
const waits = [0,0,0];
const seedReads = [0,0,0];
const maxAgeMs = [0,0,0];
const maxEngineAgeMs = [0,0,0];
let initialEquity;
let peakEquity = 0;
let markedHoldingsDrawdownUSDT = 0;
let markedHoldingsDrawdownFraction = 0;
const lastAccount = [];
let step = 0;
let forwardMax = -Infinity;
let reverseMax = -Infinity;
const finished = Symbol('end of archived interval');
const exch = pairs.map((pair,i) => ({
  GetCurrency: () => pair,
  GetQuoteCurrency: () => pair.split('_')[1],
  GetAccount() {
    const [base, quote] = pair.split('_');
    seedReads[i]++;
    lastAccount[i] = {Stocks:budget[i][base], Balance:budget[i][quote]};
    return {...lastAccount[i]};
  },
  Go(method) {
    assert.equal(method, 'GetTicker', 'Historical order branch was reached');
    assert.equal(dispatches[i], step);
    dispatches[i]++;
    return {wait() {
      assert.ok(dispatches.every(count => count === step + 1));
      assert.equal(waits[i], step);
      waits[i]++;
      const tick = ticks[step];
      assert.equal(tick[0], start + step * 500);
      const [seen, engine, , bid, ask] = tick[i + 1].map(Number);
      assert.ok(seen <= tick[0], 'Future quote');
      assert.ok(engine <= seen && tick[0] - engine <= 5000, 'Stale or forward-dated quote');
      assert.ok(0 < bid && bid <= ask);
      maxAgeMs[i] = Math.max(maxAgeMs[i], tick[0] - seen);
      maxEngineAgeMs[i] = Math.max(maxEngineAgeMs[i], tick[0] - engine);
      return {Buy:bid, Sell:ask, Last:(bid+ask)/2};
    }};
  }
}));
const ctx = {
  exchanges:exch, exchange:exch[0], _C:fn=>fn(),
  Log:()=>assert.fail('Unexpected order log'),
  LogProfit:()=>assert.fail('Unexpected P&L log'),
  Sleep(ms) {
    assert.equal(ms,500);
    assert.ok(waits.every(count=>count===step+1));
    const [a,b,c] = ticks[step].slice(1);
    forwardMax=Math.max(forwardMax,Number(a[3])-Number(b[4])/Number(c[3]));
    reverseMax=Math.max(reverseMax,Number(b[3])/Number(c[4])-Number(a[4]));
    const mid = row => (Number(row[3]) + Number(row[4])) / 2;
    const equity = shared.USDT + (direct.BTC + shared.BTC) * mid(c) + (direct.ETH + shared.ETH) * mid(b);
    initialEquity ??= equity;
    peakEquity = Math.max(peakEquity,equity);
    markedHoldingsDrawdownUSDT = Math.max(markedHoldingsDrawdownUSDT,peakEquity-equity);
    markedHoldingsDrawdownFraction = Math.max(markedHoldingsDrawdownFraction,(peakEquity-equity)/peakEquity);
    step++;
    if (step===ticks.length) throw finished;
  }
};
try {
  vm.runInNewContext(code + '\nmain()',ctx,{filename:'fmz-39-pinned.js',timeout:10000,
    contextCodeGeneration:{strings:false,wasm:false}});
  assert.fail('Early source return');
} catch (e) {
  if (e!==finished) throw e;
}
assert.deepEqual(seedReads,[1,1,1]);
assert.equal(JSON.stringify(lastAccount),JSON.stringify([
  {Stocks:1,Balance:0.5},{Stocks:1,Balance:5000},{Stocks:0.5,Balance:5000}
]));
assert.ok(forwardMax<=0.0007&&reverseMax<=0.0007);
const report={source_sha256:hash(code),tick_input_sha256:hash(bytes), start,stop, ticks:step,
  dispatches, waits, maxAgeMs, maxEngineAgeMs, seedReads, direct, shared, forwardMax, reverseMax, initialEquity, markedHoldingsDrawdownUSDT, markedHoldingsDrawdownFraction,
  market_orders:0, modeled_latency:'All three requests dispatched before their waits, each returns the most recent captured state at that same simulated clock. Zero request transport time is a scoped modeling assumption.'};
fs.writeFileSync(outputPath,JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report));
