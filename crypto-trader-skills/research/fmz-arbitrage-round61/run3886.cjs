const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib'),{createHash}=require('node:crypto');
const input=(f)=>fs.readFileSync(path.join(__dirname,f));
const SHA=(b)=>createHash('sha256').update(b).digest('hex');
const target=process.argv[2];
assert.ok(/^native3886-(first|repeat)\.json$/.test(target));
const output=path.join(__dirname,target);
process.on('uncaughtException',e=>{fs.writeFileSync(output+'.error.txt',String(e.stack||e));process.exitCode=1;});
const blob=input('job3886.json'),job=JSON.parse(blob);
assert.equal(job.publisher_provenance.source_sha256,SHA(job.source));
const get=(meta)=>{
  const b=input(meta.name);
  assert.equal(SHA(b),meta.sha256);
  return JSON.parse(gunzipSync(b));
};
const venues=['binance','huobi'];
const prep=venues.map(v=>[job.prepared.find(p=>p.venue===v&&!p.depth),job.prepared.find(p=>p.venue===v&&p.depth)]);
const tapes=prep.map(entries=>entries.map(get));
assert.ok(tapes.every(x=>x.every(arr=>arr.length===288000)));
const S=100000000, cash=BigInt(S)**2n;
const qtyLot=10**(8-job.assumed_filters.amount_decimal_places);
const goals=[1000,2000]; // Basis points in fixed 1e6 representation: 0.1% and 0.2%.
const wallets=job.wallet_example.map(x=>({base:x.BTC_atoms,cash:BigInt(x.quote_USDT)*cash}));
const seed=wallets.map(w=>({...w}));
const trades=[], profits=[], effects=[], marks=[], depthUsed=new Map();
const count={polls:0, account:[0,0], ticker:[0,0], fee:[0,0], scanOrder:[0,0], cancels:0};
let tick=tapes[0][0].findIndex((row,i)=>row&&tapes[1][0][i]&&tapes[0][1][i]&&tapes[1][1][i]);
const start=tick, done=Symbol('bounded recorded day');
let reason='sample exhausted';
const time=()=>job.t0+tick*job.step;
function complete(venue, side, price, size) {
  assert.ok(price>0 && size>0);
  const grain=prep[venue][1].observed_native_price_grid_atoms;
  const lim=Math.floor((price*S+1e-6)/grain)*grain;
  const amount=Math.floor((size*S+1e-6)/qtyLot)*qtyLot;
  assert.ok(amount>0);
  const snap=tapes[venue][1][tick];
  assert.ok(snap && snap[0]<=time());
  const wallet=wallets[venue];
  const gross=BigInt(lim)*BigInt(amount);
  const order={id:trades.length+1,venue,side,clock:time(),tick,authored_price:price,authored_qty:size,limit:lim,qty:amount,
    book:snap[0],executions:[],rejection:null};
  trades.push(order);
  if (!(side>0?wallet.cash>=gross:wallet.base>=amount)) {
    order.rejection='insufficient quote/base at submitted limit';
    return null;
  }
  if (amount/S<job.assumed_filters.minimum_base_qty || Number(gross)/Number(cash)<job.assumed_filters.minimum_quote_notional){
    order.rejection='authored limit below assumed historical minimum';
    return null;
  }
  let left=amount;
  for(const [px,cap] of snap[side>0?2:1]){
    if((px-lim)*side>0) break;
    const k=venue+'/'+side+'/'+snap[0]+'/'+px;
    const used=depthUsed.get(k)||0;
    const part=Math.min(left,cap-used);
    if(!part) continue;
    const value=BigInt(px)*BigInt(part);
    const charge=side>0?BigInt(Math.floor(part*goals[venue]/1000000)):value*BigInt(goals[venue])/1000000n;
    const btcFee=side>0?Number(charge):0;
    const quoteFee=side<0?charge:0n;
    wallet.base+=side*part-btcFee;
    wallet.cash-=BigInt(side)*value+quoteFee;
    assert.ok(wallet.base>=0&&wallet.cash>=0n);
    order.executions.push({price:px,qty:part,capacity:cap,value,feeBTCAtoms:btcFee,feeQuoteAtoms:quoteFee});
    left-=part;
    depthUsed.set(k,used+part);
    if(!left) break;
  }
  if(left){
    reason='unresolved remainder under displayed causal liquidity';
    throw done;
  }
  return order.id;
}
const exs=venues.map((venue,i)=>({
  GetName:()=>i===0?'Binance':'Huobi',
  GetCurrency:()=> 'BTC_USDT',
  GetAccount(){
    count.account[i]+=1;
    return {Balance:Number(wallets[i].cash)/Number(cash),Stocks:wallets[i].base/S,FrozenBalance:0,FrozenStocks:0};
  },
  GetTicker(){
    count.ticker[i]+=1;
    const row=tapes[i][0][tick];
    assert.ok(row&&row[0]<=time());
    return {Buy:row[1]/S,Sell:row[2]/S};
  },
  GetFee(){count.fee[i]+=1;return {Buy:job.fees_pct[venue],Sell:job.fees_pct[venue]};},
  GetMinStock:()=>job.assumed_filters.minimum_base_qty,
  GetMinPrice:()=>job.assumed_filters.minimum_quote_notional,
  GetOrders(){count.scanOrder[i]+=1;return [];},
  CancelOrder(){count.cancels+=1;assert.fail('Resting order missing its market replay');},
  Buy(p,q){return complete(i,1,p,q);},
  Sell(p,q){return complete(i,-1,p,q);},
}));
class HistoricalDate extends Date{
  constructor(...args){super(...(args.length?args:[time()/1000]));}
}
const ambient={...job.defaults,exchanges:exs,Date:HistoricalDate,Log(){},Version:()=> 'isolated-recorded-market-replay',
  HttpQuery(...args){effects.push(args);assert.fail('Default disabled stop-out may not send alerts');},
  LogProfit(...args){profits.push({time:time(),tick,source_args:args,orders_seen:trades.length,
    wallet_state:wallets.map(w=>({...w}))});},
  Sleep(ms){
    assert.equal(ms,300);
    count.polls+=1;tick+=1;
    if(tick===tapes[0][0].length) throw done;
  }
};
try{
  vm.runInNewContext(job.source+'\nmain()',ambient,{
    filename:'pinned-3886.js',timeout:80000,contextCodeGeneration:{strings:false,wasm:false}
  });
  assert.fail('Session must reach recorded boundary');
}catch(e){if(e!==done)throw e;}
const result={seed,final:wallets,clockStart:start,clockEnd:tick,count,reason,trades,profits,effects,
  source_sha256:SHA(job.source),host_sha256:SHA(input(path.basename(__filename))),job_sha256:SHA(blob)};
fs.writeFileSync(output,JSON.stringify(result,(_,v)=>typeof v==='bigint'?v.toString():v)+'\n');
