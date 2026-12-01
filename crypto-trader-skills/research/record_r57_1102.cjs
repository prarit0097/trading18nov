const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const path=require('node:path');
const nativeProcess=require('node:process');
nativeProcess.env.TZ='UTC';
const Library=require('./fmz-wasm-engine.cjs');
const job=JSON.parse(fs.readFileSync(path.join(__dirname,'job1102.json'),'utf8'));
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
assert.equal(sha(job.source),job.source_sha256);
const cloned=x=>JSON.parse(JSON.stringify(x));
const windowOver=Symbol('first cycle complete');

function evaluate(name,wallet,signedSize,positionPrice,persisted=null){
  let time=job.recorded_quote_tape.observations[0].decision_ms;
  const initial=time;
  let saved=cloned(persisted);
  let wrote=0;
  const requests=[];
  const proposals=[];
  const resetCalls=[];
  const logs=[];
  const timerTicks=[];
  const returns=[];
  function recordedDate(...args){return args.length>0?new Date(...args):new Date(time);}
  const market=(method,endpoint,encoded)=>{
    const args=Object.fromEntries(new URLSearchParams(encoded));
    requests.push({time,method,endpoint,args});
    if(endpoint==='/v2/private/wallet/balance'&&method==='GET'){
      assert.equal(args.coin,'BTC');
      return {ret_code:0,result:{BTC:{wallet_balance:wallet}}};
    }
    assert.equal(args.symbol,'BTCUSD');
    if(endpoint==='/v2/private/position/list'&&method==='GET') return {ret_code:0,result:{entry_price:positionPrice,size:Math.abs(signedSize),side:signedSize<0?'Sell':signedSize>0?'Buy':'None'}};
    if(endpoint==='/v2/private/order'&&method==='GET') {
      assert.equal(args.order_id,undefined,'stop before fill tracking');
      return {ret_code:0,result:[]};
    }
    if(endpoint==='/v2/public/tickers'&&method==='GET'){
      const quote=job.recorded_quote_tape.observations.findLast(q=>q.decision_ms<=time);
      assert.ok(Number(quote.local_timestamp)<=time*1000);
      return {ret_code:0,result:[{bid_price:quote.bid_price,ask_price:quote.ask_price}]};
    }
    if(endpoint==='/v2/private/order/create'&&method==='POST'){
      assert.equal(args.time_in_force,'PostOnly');
      assert.equal(args.order_type,'Limit');
      proposals.push(args);
      return {ret_code:1}; // Capture only; no execution/fill model.
    }
    throw Error(`Unexpected path ${method} ${endpoint}`);
  };
  const scope=vm.createContext({
    ...job.params,
    Chart:()=>({reset:()=>resetCalls.push('chart'),add:()=>null}),
    Log:(...args)=>logs.push(cloned(args)),
    LogReset:()=>null,LogProfitReset:()=>resetCalls.push('profit'),LogVacuum:()=>null,LogProfit:()=>null,
    LogStatus:content=>returns.push(cloned(content)),
    GetCommand:()=>null,_CDelay:()=>null,
    _C:call=>call(),_N:(number,digits)=>Math.round(number*10**digits)/10**digits,
    _G:(key,...extra)=>{
      assert.equal(key,'transactionalData');
      if(extra.length){wrote++;saved=cloned(extra[0]);}
      return cloned(saved);
    },
    Sleep:ms=>{
      assert.equal(ms,3000);
      timerTicks.push(ms);
      if(time!==initial) throw windowOver;
      time+=ms;
    },
    Date:recordedDate,
    exchange:{IO:(type,method,endpoint,query)=>{assert.equal(type,'api');return market(method,endpoint,query);},GetOrders:()=>[],CancelOrder:()=>{throw Error('unexpected cancel');}}
  },{codeGeneration:{strings:false,wasm:false}});
  vm.runInContext(job.source,scope,{timeout:2000,filename:'archived_1102.js'});
  try{vm.runInContext('main()',scope,{timeout:2000});assert.fail('Expected controlled end');} catch(e){if(e!==windowOver)throw e;}
  assert.equal(wrote,persisted===null?1:0);
  if(persisted===null) assert.equal(saved.initTime,initial);
  return {name,wallet,signedSize,positionPrice,persisted,ledgerWrites:wrote,saved,proposals,requests,resetCalls,timerTicks};
}

async function main(){
  await new Promise(r=>setTimeout(r,300));
  const nativeFeeds=[];
  global.__offlineProbe=u=>{
    const url=new URL(u);
    const query=url.searchParams;
    assert.equal(url.origin+url.pathname,'https://q.fmz.com/data/history');
    assert.equal(query.get('eid'),'Futures_Bybit');
    assert.equal(query.get('event'),'feed');
    const symbol=query.get('symbol');
    assert.match(symbol,/^BTC_USD\.(swap|funding|index)$/);
    const period=query.get('period');
    const file=path.join(__dirname,`${symbol.split('.')[1]}-${period}.json`);
    const archive=JSON.parse(fs.readFileSync(file,'utf8'));
    const data=archive.data.filter(row=>row[0]>=Number(query.get('from'))*1000&&row[0]<=Number(query.get('to'))*1000);
    assert.ok(data.length>0,u);
    nativeFeeds.push({url:u,bars:data.length});
    return JSON.stringify({...archive,data});
  };
  const ctx=Library.VCtx({start:'2022-06-01 00:00:00',end:'2022-06-01 00:01:00',period:'1m',basePeriod:'1m',exchanges:[{eid:'Futures_Bybit',currency:'BTC_USD',balance:0,stocks:0.12}]});
  let host;
  try{
    const native=ctx.scope;
    const pair=native.exchange.GetCurrency();
    assert.equal(pair,'BTC_USD');
    function query(endpoint,args){
      try{return {value:native.exchange.IO('api','GET',endpoint,args)};}
      catch(error){return {error:String(error)};}
    }
    const ticker=native.exchange.GetTicker();
    assert.equal(ticker.Symbol,'BTC_USD.swap');
    host={pair,nativeTicker:ticker,nativeFeeds,position:query('/v2/private/position/list','symbol=BTCUSD'),wallet:query('/v2/private/wallet/balance','coin=BTC'),ticker:query('/v2/public/tickers','symbol=BTCUSD')};
    assert.ok(nativeFeeds.length>0);
  }finally{ctx.Join();}
  const first=evaluate('cold / collateral 0.12 BTC, 1500 USD short',0.12,-1500,31000);
  const second=evaluate('cold / collateral 0.24 BTC, 1500 USD short',0.24,-1500,31000);
  const third=evaluate('cold / collateral 0.12 BTC, flat response at zero entry',0.12,0,0);
  const warm=evaluate('persisted ledger / same collateral and position as first',0.12,-1500,31000,{...first.saved,initTime:1,initAssets:3100});
  assert.ok(first.proposals.length>0 && second.proposals.length>0);
  assert.notDeepEqual(first.proposals,second.proposals);
  assert.equal(third.proposals.length,0);
  assert.deepEqual(first.proposals,warm.proposals);
  assert.notEqual(first.saved.initAssets,warm.saved.initAssets);
  const result={host,mode:'authored JavaScript executed under isolated recording VM; state controls are hypothetical; endpoint calls are captured only',engine_sha256:sha(fs.readFileSync(path.join(__dirname,'fmz-wasm-engine.cjs'))),worker_sha256:sha(fs.readFileSync(__filename)),archive_sha256:job.archive_sha256,source_sha256:job.source_sha256,cases:[first,second,third,warm]};
  fs.writeFileSync(path.join(__dirname,'receipt'+(nativeProcess.argv[2]||'')+'.json'),JSON.stringify(result,null,2)+'\n');
}
main().catch(error=>{
  fs.writeFileSync(path.join(__dirname,'worker-error.txt'),String(error.stack||error)+'\n');
  nativeProcess.exitCode=1;
});