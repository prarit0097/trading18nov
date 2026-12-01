const assert=require('node:assert/strict');
const fs=require('node:fs'), vm=require('node:vm'), path=require('node:path');
const {createHash}=require('node:crypto');
const hash=(x)=>createHash('sha256').update(x).digest('hex');
const tag=process.argv[2];
assert.ok(/^native4352-(first|repeat)\.json$/.test(tag));
const input=fs.readFileSync(path.join(__dirname,'job4352.json'));
const job=JSON.parse(input);
assert.equal(hash(job.source),job.publisher.source_sha256);
const symbols=[job.defaults.SYMBOL1,job.defaults.SYMBOL2];
const toNative=(x)=>x.replace('_','-').replace('.swap','-SWAP');
const liveMarket=Object.fromEntries(symbols.map((s)=>{
  const n=toNative(s);
  const entry=job.market_rows[n].trades;
  return [s,{Symbol:s,CtVal:job.contract_face_base_assumption_by_symbol[n],AmountPrecision:entry.amount_precision}];
}));
const spotLiquidity=(symbol,method,qty)=>{
  const m=toNative(symbol);
  const trail=job.market_rows[m].book_snapshot_5;
  const book=trail.witness;
  const side=['buy','closesell'].includes(method)?'asks':'bids';
  let left=qty,sum=0,fills=[];
  for(let i=0;i<5&&left>1e-9;i++){
    const size=+book[side+'['+i+'].amount'],price=+book[side+'['+i+'].price'];
    const q=Math.min(size,left);
    if(!q) continue;
    fills.push([price,q]); left-=q; sum+=q*price*liveMarket[symbol].CtVal;
  }
  return {sufficient_visible_contracts:left<1e-9,
    native_book_time:book.local_timestamp,recorded_capacity_slices:fills,
    notional_if_crosses_visible_depth:sum};
};
function probe(mode, positions, cold) {
  const traces=[], orders=[];
  const exchange={
    SetContractType(s){assert.equal(s,'swap');traces.push(['SetContractType',s]);},
    SetMarginLevel(n){assert.equal(n,10);traces.push(['SetMarginLevel',n]);},
    GetMarkets(){traces.push(['GetMarkets']);return cold?{[symbols[0]]:liveMarket[symbols[0]]}:liveMarket;},
    GetTicker(s){
      traces.push(['GetTicker',s]);
      const last=job.market_rows[toNative(s)].trades.witness;
      assert.ok(+last.local_timestamp<=job.cut_us);
      return {Last:+last.price};
    },
    GetPositions(k){assert.equal(k,'');traces.push(['GetPositions',k]);return positions;},
    GetName(){return 'Futures_OKCoin';},
    CreateOrder(s,dir,p,q){
      assert.equal(p,-1); assert.ok(q>0);
      assert.ok(Number.isInteger(q*10**liveMarket[s].AmountPrecision+1e-10) || Math.abs(q*10**liveMarket[s].AmountPrecision-Math.round(q*10**liveMarket[s].AmountPrecision))<1e-9);
      orders.push({symbol:s,side:dir,mode,price:p,quantity:q,bbo:spotLiquidity(s,dir,q)});
      return null;
    }
  };
  const env={...job.defaults,DIRECTION:mode,exchange,PD_LONG:0,PD_SHORT:1,
    _N:(a,n)=>Math.trunc(a*10**n)/10**n,Log(){}};
  let result=null,error=null;
  try{
    result=vm.runInNewContext(job.source+'\nmain()',env,{
      filename:'pinned-4352.js',timeout:8000,contextCodeGeneration:{strings:false,wasm:false}
    });
  } catch(failure){ error={name:failure.name,message:failure.message}; }
  return {traces,orders,result,error};
}
const example=probe(0,[],false);
assert.equal(example.orders.length,2);
assert.ok(example.orders.every(o=>o.bbo.sufficient_visible_contracts));
const seeded=example.orders.map((entry)=>({Symbol:entry.symbol,Type:entry.side==='buy'?0:1,Amount:entry.quantity}));
const probes={
  publisher_default:example,alternate_direction:probe(1,[],false),
  no_position_close_probe:probe(2,[],false),conditional_close_from_seed:probe(2,seeded,false),
  conditional_reverse_from_seed:probe(3,seeded,false),cold_backtest_metadata_probe:probe(0,[],true)
};
assert.deepEqual(probes.alternate_direction.orders.map(x=>x.side),['sell','buy']);
assert.equal(probes.no_position_close_probe.orders.length,0);
assert.deepEqual(probes.conditional_close_from_seed.orders.map(x=>x.side),['closebuy','closesell']);
assert.deepEqual(probes.conditional_reverse_from_seed.orders.map(x=>x.side),['closebuy','sell','closesell','buy']);
assert.equal(probes.cold_backtest_metadata_probe.orders.length,0);
assert.equal(probes.cold_backtest_metadata_probe.error.name,'TypeError');
fs.writeFileSync(path.join(__dirname,tag),JSON.stringify({job_sha256:hash(input),source_sha256:hash(job.source),host_sha256:hash(fs.readFileSync(__filename)),probes})+'\n');
