const fs = require('node:fs');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const [enginePath, localR136, outputPath] = process.argv.slice(2);
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const read = path => fs.readFileSync(localR136+'/'+path);
const start = Date.parse('2026-12-02T13:00:00Z');
const end = start + 60000;
const schema = ['time','asks','bids','close','vol','position','trades'];
const inputs = {
  HTX:{metadata:'paired-fmz-4807/htx-candles.body',tape:'htx-okx-4807/htx.ndjson'},
  OKX:{metadata:'paired-fmz-4807/okx.body',tape:'htx-okx-4807/okx.ndjson'},
};
for (const [venue,item] of Object.entries(inputs)) {
  const m = read(item.metadata), file = read(item.tape);
  item.raw_sha256 = sha(file);
  item.metadata_sha256 = sha(m);
  const detail = JSON.parse(m).detail;
  assert.equal(detail.eid,venue);
  const bounds = [10**detail.quotePrecision,10**detail.basePrecision];
  const levels = side => side.slice(0,3).map(x => x.slice(0,2).map((v,i) => Math.round(+v*bounds[i])));
  const rows = file.toString('utf8').split(/\r?\n/).filter(Boolean).map(JSON.parse)
    .filter(x => x.kind==='depth' && x.receive_ms>=start && x.receive_ms<end)
    .map(x => {
      const asks=levels(x.data.asks),bids=levels(x.data.bids);
      return [x.receive_ms,asks,bids,bids[0][0],0,0,[]];
    });
  assert(rows.length>10&&rows.every((r,i)=>!i||r[0]>=rows[i-1][0]));
  item.body=JSON.stringify({detail,schema,data:rows});
  item.nearestBBO = [rows[0][0],rows[0][2][0][0]/bounds[0],rows[0][1][0][0]/bounds[0]];
  item.rows=rows.length;
}
const queries=[];
global.__offlineProbe=raw=>{
  const u=new URL(raw);
  const venue=u.searchParams.get('eid');
  assert.equal(u.origin+u.pathname,'https://q.fmz.com/data/history');
  assert.equal(u.searchParams.get('symbol'),'BTC_USDT');
  assert.equal(+u.searchParams.get('to')*1000,end);
  assert(inputs[venue]);
  queries.push(raw);
  return inputs[venue].body;
};
const engine = require(enginePath);
setTimeout(()=>{
  try {
    const host=engine.VCtx({start:'2026-12-02 13:00:00',end:'2026-12-02 13:01:00',period:'1m',basePeriod:'1m',
      exchanges:Object.keys(inputs).map(eid=>({eid,currency:'BTC_USDT',balance:15000,stocks:2}))});
    const c=host.scope;
    assert.equal(c.IsVirtual(),true);
    const names=c.exchanges.map(e=>e.GetName());
    assert.deepEqual(names,['HTX','OKX']);
    const books=c.exchanges.map(e => {
      const a=e.GetDepth();
      assert.equal(a.Bids.length,3);
      assert.equal(a.Asks.length,3);
      return {
        venue:e.GetName(),bid:a.Bids[0],ask:a.Asks[0],virtual_time:new c.Date().getTime(),Go:typeof e.Go,
      };
    });
    assert.equal(new Set(queries.map(q=>new URL(q).searchParams.get('eid'))).size,2);
    const states=JSON.parse(host.Join());
    assert(states.Finished);
    const result={
      scope:'Offline two-venue routing control with existing captured order-book snapshots only. Clock uses capture receipt time, output depth uses archived instrument tick and quantity scales.',
      engine_sha256:sha(fs.readFileSync(enginePath)),venues:Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,{
        metadata_sha256:v.metadata_sha256,raw_sha256:v.raw_sha256,staged_input_sha256:sha(v.body),
        snapshots:v.rows,first_depth_clock_bid_ask:v.nearestBBO,
      }])),queries,books,finished:states.Finished,
    };
    fs.writeFileSync(outputPath,JSON.stringify(result,null,2)+'\n');
    console.log(JSON.stringify(result));
  } catch(e) {console.error(String(e?.stack||e).slice(0,1500));process.exitCode=1;}
},700);
