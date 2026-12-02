const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [enginePath,srcPath,tapePath,outPath]=process.argv.slice(2);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const engine= require(enginePath), sourceDoc=fs.readFileSync(srcPath), tape=fs.readFileSync(tapePath);
assert.equal(sha(sourceDoc),'fc2225faba6f0edda82124c2553d88f1fb0521e9c49f5232c5524b35f19938b3');
const src=sourceDoc.toString('utf8').match(/[`]{3}\s*javascript\r?\n([\s\S]+?)\r?\n[`]{3}/)[1];
const srcHash=sha(src+String.fromCharCode(10));
assert.equal(srcHash,'e4b9ab602f9b07f97b8d5d16b63a44a851563e33d9d22f0ff7e5ac9dd852728f');
const requests=[];
global.__offlineProbe=raw=>{
 const u=new URL(raw),id=u.searchParams.get('symbol');
 requests.push(raw);
 assert.equal(u.hostname,'q.fmz.com');assert.equal(u.searchParams.get('eid'),'Futures_OKX');
 assert(id==='BTC_USD.this_week',`Unexpected requested instrument ${id}`);
 return tape.toString('utf8');
};
const numeric={Symbol:'this_week',MarginLevel:10,OpAmount:1,MaxSpace:.5,SlidePrice:.1,StopProfit:.2,StopLoss:.1,
 ReverseRate:2,MaxLoss:10,MinStock:.01,SaveLocal:false,Interval:1,OpType:0,OpMode:0,ReverseMode:0};
setTimeout(()=>{
 try {
 const ctx=engine.VCtx({start:'2026-09-04 00:00:00',end:'2026-09-04 08:00:00',period:'1m',basePeriod:'1m',
  exchanges:[{eid:'Futures_OKX',currency:'BTC_USD',balance:0,stocks:1,fee:[.02,.05]}]});
 const c=ctx.scope, e=c.exchange, ex={...e}, now=()=>new c.Date().getTime();
 assert.equal(c.IsVirtual(),true);
 const events=[],profits=[],logs=[],observed=[],initial=[];
 const stop=Symbol('first authored realized cycle');
 const methods=['GetTicker','GetAccount','GetPosition','GetOrders','SetContractType','SetMarginLevel','SetDirection','Buy','Sell','CancelOrder'];
 for(const key of methods) ex[key]=(...args)=>{
  let before=now(), value=e[key](...args), after=now();
  const row={k:key,args,value,before,after};
  if(initial.length<65)initial.push(row);
  if(['GetTicker','GetAccount','GetPosition','GetOrders'].includes(key)) {
   if(observed.length>=12)observed.shift();
   observed.push(row);
  } else events.push({...row,observed:observed.slice()});
  return value;
 };
 let reason;
 try {
  new vm.Script(src+'\nmain()', {filename:'pinned-fmz-3648.js'}).runInNewContext({
   ...c,...numeric,exchange:ex,exchanges:[ex],Log(...args){logs.push([now(),args]);return c.Log(...args);},
   LogProfit(...args){profits.push([now(),args]);c.LogProfit(...args);throw stop;},
  }, {timeout:16000,contextCodeGeneration:{strings:false,wasm:false}});
  reason='source return';
 } catch(error){reason=error===stop?'first authored realized cycle':String(error)==='EOF'?'engine native EOF':String(error?.stack||error);}
 let post=null;
 if(reason==='first authored realized cycle'){
  post={clock:now(),history:e.GetHistoryOrders(),orders:e.GetOrders(),positions:e.GetPosition(),account:e.GetAccount()};
 }
 const result=JSON.parse(ctx.Join());
 const proof={source_sha256:srcHash,engine_sha256:sha(fs.readFileSync(enginePath)),tape_sha256:sha(tape),
  requests,initial,events,profits,reason,post,logs:logs.slice(-80),finished:result.Finished,host_status:result.BacktestStatus,
  host_runtime_order_logs:result.RuntimeLogs.filter(row=>row[2]===0||row[2]===1).slice(0,80),host_time:result.Time,
  terminal:result.Snapshots?.at(-1),simulated_collateral_btc:1,assumed_maker_taker_pct:[.02,.05]};
 fs.writeFileSync(outPath,JSON.stringify(proof,null,2)+'\n');
 console.log(JSON.stringify({reason,requests,events:events.map(r=>[r.k,r.args,r.value,r.before]).slice(0,22),profits,post,head:initial.slice(0,8)}));
 } catch(e){console.error(String(e?.stack||e).slice(0,1700));process.exitCode=1}
},700);


