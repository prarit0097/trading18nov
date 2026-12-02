const fs = require('node:fs');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const [enginePath, metadataPath, capturedPath, outputPath, test] = process.argv.slice(2);
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const metadataRaw = fs.readFileSync(metadataPath);
const actualRaw = fs.readFileSync(capturedPath);
const detail = JSON.parse(metadataRaw).detail;
assert.equal(detail.eid,'OKX');
assert.equal(detail.priceTick,.1);
assert.equal(detail.quotePrecision,1);
assert.equal(detail.basePrecision,8);
const original = actualRaw.toString('utf8').split(/\r?\n/).filter(Boolean)
  .map(record => JSON.parse(record)).find(row => row.kind === 'depth' &&
    row.receive_ms === 1796216400197 && row.data.ts === '1796216401405');
assert(original);
assert.deepEqual(original.data.bids[0].slice(0,2),['60032.2','0.21482055']);
assert.equal(original.data.asks[0][0],'60032.3');
const nativeLevels = prices => prices.slice(0,3).map(level => [
  Math.round(+level[0]*10),Math.round(+level[1]*100000000),
]);
const bid = nativeLevels(original.data.bids);
const ask = nativeLevels(original.data.asks);
const table = {
  'on-grid':{limit:60031.10},
  'off-grid':{limit:60031.11},
  'touch-grid':{limit:60031.10,shift:11},
  'touch-off-grid':{limit:60031.11,shift:11},
};
const testCase = table[test];
assert(testCase);
if (testCase.shift) for (const levels of [ask,bid]) {
  for(const level of levels) level[0]-=testCase.shift;
}
const start = Date.parse('2026-12-02T13:00:00Z');
assert.equal(start,1796216400000);
const end = start + 60000;
const snapshotReplay = Array.from({length:599}, (_,i) => [
  start+100+i*100,ask,bid,bid[0][0],0,0,[],
]);
const response = JSON.stringify({
  detail,schema:['time','asks','bids','close','vol','position','trades'],data:snapshotReplay,
});
const calls = [];
global.__offlineProbe = text => {
  const u = new URL(text);
  assert.equal(u.origin + u.pathname,'https://q.fmz.com/data/history');
  assert.equal(u.searchParams.get('eid'),'OKX');
  assert.equal(u.searchParams.get('symbol'),'BTC_USDT');
  assert.equal(+u.searchParams.get('to')*1000,end);
  calls.push(text);
  return response;
};
const engine = require(enginePath);
const officialSHA = sha(fs.readFileSync(enginePath));
assert.equal(officialSHA,'10759660cb8d8979176908703326e8e2a83d9f25edc31e11e0b22330f7d3b483');
setTimeout(() => {
  try {
    const host = engine.VCtx({start:'2026-12-02 13:00:00',end:'2026-12-02 13:01:00',
      period:'1m',basePeriod:'1m',exchanges:[{eid:'OKX',currency:'BTC_USDT',balance:15000,stocks:2}]});
    const c = host.scope;
    const before = c.exchange.GetAccount();
    const market = c.exchange.GetDepth();
    const submitted = new c.Date().getTime();
    assert.equal(c.IsVirtual(),true);
    assert.equal(before.Stocks,2);
    assert.equal(market.Bids[0].Price,bid[0][0]/10);
    assert(market.Bids[0].Amount>=.02);
    const id = c.exchange.Sell(testCase.limit,.02);
    c.Sleep(1000);
    const order = id ? c.exchange.GetOrder(id) : null;
    const open = c.exchange.GetOrders();
    const after = c.exchange.GetAccount();
    const status = JSON.parse(host.Join());
    const report = {
      test, submitted_limit:testCase.limit, submitted_btc:0.02, engine_sha256:officialSHA,
      venue_metadata_sha256:sha(metadataRaw), capture_sha256:sha(actualRaw), native_source_book:original,
      replay_fixture_sha256:sha(response), repeat_fixture:true, shifted_price_units:testCase.shift||0,
      order_book:market, submitted_virtual_clock:submitted,before,id,order,open,after,
      finished:status.Finished, snapshots:status.Snapshots, runtime_logs:status.RuntimeLogs, calls,
    };
    fs.writeFileSync(outputPath,JSON.stringify(report,null,2)+'\n');
    console.log(JSON.stringify({test,id,order,open,after,bid:market.Bids[0].Price}));
  } catch (error) { console.error(String(error?.stack||error).slice(0,1500)); process.exitCode=1; }
},700);
