'use strict';
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const crypto=require('node:crypto'), zlib=require('node:zlib'), vm=require('node:vm');
const fmz=require('./fmz-wasm-engine.cjs');
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const file=name=>path.join(__dirname,name);
const read=name=>fs.readFileSync(file(name));
const out=(name,data)=>fs.writeFileSync(file(name),data);
const start=Date.parse('2026-09-08T16:00:00Z'), end=Date.parse('2026-09-10T16:00:00Z');
const stop=Symbol('end of selected interval');
const filename=process.argv[2]; const hostProcess=process;
function replay(job){
  const market=job.market, requests=[];
  const daily=new Map();
  for(const row of market.data){
    const bucket=Math.floor((row[0]+28800000)/86400000)*86400000-28800000;
    const prior=daily.get(bucket);
    if(prior){prior[2]=Math.max(prior[2],row[2]);prior[3]=Math.min(prior[3],row[3]);prior[4]=row[4];prior[5]+=row[5];}
    else daily.set(bucket,[bucket,...row.slice(1)]);
  }
  global.__offlineProbe=text=>{
    const u=new URL(text),q=u.searchParams;
    assert.equal(u.origin+u.pathname,'https://q.fmz.com/data/history');
    assert.equal(q.get('eid'),'Futures_OKCoin');
    assert.equal(q.get('symbol'),'BTC_USD.quarter');
    const period=q.get('period'); assert.ok(['60000','86400000'].includes(period));
    const a=+q.get('from')*1000,b=+q.get('to')*1000;
    const candles=(period==='60000'?market.data:[...daily.values()]).filter(row=>a<=row[0]&&row[0]<=b);
    assert.ok(candles.length);
    requests.push([a,b,candles.length,q.get('event'),period]);
    return JSON.stringify({...market,data:candles});
  };
  const ctx=fmz.VCtx({start:'2026-09-08 16:00:00 +0000',end:'2026-09-10 16:02:00 +0000',period:'1d',basePeriod:'1m',exchanges:[{eid:'Futures_OKCoin',currency:'BTC_USD',balance:0,stocks:.1,fee:[.02,.05]}]});
  const s=ctx.scope,e=s.exchange,now=()=>s.Date.now();
  const orders=[], choices=[], chartDays=[];
  let direction, lastDay, lastRecords;
  const contract=e.SetContractType;
  e.SetContractType=x=>{
    assert.equal(x,'quarter');
    const receipt=contract(x);
    assert.equal(receipt.InstrumentID,'BTC-USD-260925');
    assert.equal(receipt.VolumeMultiple,100);
    choices.push(receipt);
    return receipt;
  };
  const setDirection=e.SetDirection;
  e.SetDirection=x=>{direction=x;return setDirection(x);};
  for(const method of ['Buy','Sell']){
    const fn=e[method];
    e[method]=(p,q,...args)=>{
      const ticket=fn(p,q,...args);
      orders.push({ts:now(),method,direction,p,q,ticket,bar:lastRecords.at(-1)});
      return ticket;
    };
  }
  Object.assign(s,job.params,{$:{PlotRecords(rows){
    lastRecords=rows;
    if(lastDay!==rows.at(-1).Time){lastDay=rows.at(-1).Time;chartDays.push({lookup:now(),bars:rows.slice(-5)});}
  },PlotHLine(value,label){chartDays.at(-1)[label]=value;},PlotFlag(){}}});
  const sleep=s.Sleep;
  s.Sleep=ms=>{if(now()+ms>=end)throw stop;return sleep(ms);};
  assert.equal(now(),start);
  assert.equal(sha(Buffer.from(job.script)),job.source_sha256);
  try{
    vm.runInNewContext(job.script+'\nmain();',s,{timeout:90000,filename:'FMZ-260.js',contextCodeGeneration:{strings:false,wasm:false}});
    assert.fail('unexpected strategy return');
  }catch(err){if(err!==stop)throw err;}
  const cut=now(),positions=e.GetPosition(),account=e.GetAccount(),resting=e.GetOrders();
  for(const o of orders)if(o.ticket)o.order=e.GetOrder(o.ticket);
  const joined=ctx.Join();
  assert.ok(cut<=end&&end-cut<1000);
  const snapshots=(typeof joined==='string'?JSON.parse(joined):joined).Snapshots;
  return {requests,choices,chartDays,orders,positions,account,resting,cut,snapshots};
}
setTimeout(()=>{
  try {
    const input=read('round52-260-input.json.gz');
    const receipt=replay(JSON.parse(zlib.gunzipSync(input)));
    receipt.input_sha256=sha(input);receipt.worker_sha256=sha(fs.readFileSync(__filename));
    receipt.engine_sha256=sha(read('fmz-wasm-engine.cjs'));
    out(filename,zlib.gzipSync(JSON.stringify(receipt)));
  }catch(err){out('failure.txt',String(err.stack||err));hostProcess.exitCode=1;}
},500);
