const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const [enginePath, documentPath, feedDir, outputPath, probeText] = process.argv.slice(2);
const probeAfterOrderCalls = Number(probeText || 0);
assert.equal(hash(fs.readFileSync(enginePath)), '10759660cb8d8979176908703326e8e2a83d9f25edc31e11e0b22330f7d3b483');
const document = fs.readFileSync(documentPath);
assert.equal(hash(document), 'ad0bc27bd7f17da91b102207736ded174081ddccd08b749997f70094242df436');
const code = document.toString('utf8').match(/[`]{3}\s*javascript\r?\n([\s\S]+?)\r?\n[`]{3}/)[1];
assert.equal(hash(code), '49011090fefe430b2c37c522b7637b4af8849c1d482a6e6f864a5342f8607434');
const manifestBytes = fs.readFileSync(path.join(feedDir,'engine-feed-manifest.json'));
const manifest = JSON.parse(manifestBytes);
const {start_ms:start,end_exclusive_ms:end} = manifest;
const venues = ['HTX','OKX'];
const feeds = {};
const available = {};
for (const venue of venues) {
  const declared = manifest.markets[venue];
  const raw = fs.readFileSync(path.join(feedDir,declared.file));
  assert.equal(hash(raw),declared.sha256);
  const market = JSON.parse(raw);
  assert.equal(market.detail.eid,venue);
  assert.equal(market.detail.symbol,'BTC_USDT');
  assert.deepEqual(market.schema,['time','asks','bids','close','vol','position','trades']);
  assert(market.data.length>10&&market.data[0][0]===start&&market.data.at(-1)[0]<end);
  feeds[venue] = raw.toString('utf8');
  available[venue] = market.data.at(-1)[0];
}
const requests = [];
global.__offlineProbe = request => {
  const url = new URL(request);
  const venue = url.searchParams.get('eid');
  assert.equal(url.origin + url.pathname,'https://q.fmz.com/data/history');
  assert.equal(url.searchParams.get('symbol'),'BTC_USDT');
  assert.equal(+url.searchParams.get('to') * 1000,end);
  assert(feeds[venue]);
  requests.push(request);
  return feeds[venue];
};
const engine = require(enginePath);
const fmzDate = value => new Date(value).toISOString().slice(0,19).replace('T',' ');
const funded = {btc:2,usdt:15000,fee_maker_pct:0.15,fee_taker_pct:0.20};
const parameters = {jizhun:1,fanwei:5,maxliang:0.5,xianbijia:6000,lirun:1,zhanghushu:12};
const orderMethod = new Set(['Buy','Sell','CancelOrder','GetOrder']);
setTimeout(() => {
  try {
    const ctx = engine.VCtx({start:fmzDate(start),end:fmzDate(end),period:'1m',basePeriod:'1m',
      exchanges:venues.map(eid=>({eid,currency:'BTC_USDT',balance:funded.usdt,stocks:funded.btc,
        fee:[funded.fee_maker_pct,funded.fee_taker_pct]}))});
    const c=ctx.scope;
    assert.equal(c.IsVirtual(),true);
    const clock=()=>new c.Date().getTime();
    const limit=Symbol('fixed cutoff');
    const probe=Symbol('separate initial order read');
    const operations=[],orderCalls=[],logs=[];
    const wrap=(ex,i)=>{
      const venue=venues[i];
      const check=()=>{
        const t=clock();
        if(t>=end) throw limit;
        return t;
      };
      const make=(method,args,async)=>{
        const e={venue,method,args,async,start:check()};
        operations.push(e);
        if(orderMethod.has(method))orderCalls.push(e);
        return e;
      };
      const proxy={...ex};
      for(const method of ['GetDepth','GetAccount','GetOrders','GetOrder','Buy','Sell','CancelOrder']) {
        proxy[method]=(...args)=>{
          const e=make(method,args,false);
          const result=ex[method](...args);
          e.end=clock();e.result=result;
          if ((method==='Buy'||method==='Sell') && probeAfterOrderCalls===orderCalls.length) throw probe;
          return result;
        };
      }
      proxy.Go=(method,...args)=>{
        const e=make(method,args,true);
        const result=ex.Go(method,...args);
        e.end=clock();
        e.wait_type=typeof result?.wait;
        if (!result || typeof result.wait!=='function') return result;
        return {...result,wait(...args){
          e.wait_start=check();
          const value=result.wait(...args);
          e.wait_end=clock();e.result=value;
          return value;
        }};
      };
      return proxy;
    };
    const exchanges=c.exchanges.map(wrap);
    const sandbox={...c,...parameters,exchanges,exchange:exchanges[0],
      Log(...args){logs.push({clock:clock(),args});return c.Log(...args);},
      Sleep(ms){
        const t=clock();
        if (t>=end || t+ms>=end) { operations.push({method:'Sleep',args:[ms],start:t,end,clipped:true});throw limit; }
        const e={method:'Sleep',args:[ms],start:t}; operations.push(e);
        const result=c.Sleep(ms);e.end=clock();return result;
      },
    };
    let reason;
    try {
      new vm.Script(code+'\nmain()', {filename:'pinned-fmz-30573.js'}).runInNewContext(sandbox,{
        timeout:10000,contextCodeGeneration:{strings:false,wasm:false},
      });
      reason='unexpected return';
    } catch(error) {
      reason=error===probe?'initial pair diagnostic cut':error===limit?'fixed cutoff':String(error)==='EOF'?'FMZ native EOF':String(error?.stack||error);
    }
    const inspected = reason==='initial pair diagnostic cut' ? c.exchanges.map((ex,i) => {
      const order=ex.GetOrder(1),account=ex.GetAccount();
      return {venue:venues[i],clock:clock(),order,account};
    }) : null;
    const joined=JSON.parse(ctx.Join());
    const proof={
      strategy_id:4807,engine_sha256:hash(fs.readFileSync(enginePath)),
      document_sha256:hash(document),code_sha256:hash(code),feed_manifest_sha256:hash(manifestBytes),
      scope:'Exact authored source in FMZ local simulation, with independent public HTX and OKX tape feeds and offline URL callback.',
      funded,parameters,start,end,available,requests,operations,orderCalls,logs,reason,inspected,joined,
    };
    fs.writeFileSync(outputPath,JSON.stringify(proof,null,2)+'\n');
    console.log(JSON.stringify({
      reason, operations:operations.length,orderCalls,logs:logs.length,joinedFields:Object.keys(joined),
      finished:joined.Finished,orderRows:joined.Orders,inspected,
      finalSnapshot:joined.Snapshots?.at(-1),rawRuntimeLogs:joined.RuntimeLogs?.filter(x=>x[1]===6||x[1]===7).slice(0,4),
    }));
    assert(['fixed cutoff','FMZ native EOF','initial pair diagnostic cut'].includes(reason),reason);
  } catch (error) {console.error(String(error?.stack||error).slice(0,1800));process.exitCode=1;}
},700);

