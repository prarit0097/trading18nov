'use strict'
const fs=require('node:fs')
const path=require('node:path')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const crypto=require('node:crypto')
const read=n=>fs.readFileSync(path.join(__dirname,n))
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const source=JSON.parse(read('job.json')).source
const normalized=source.split(/\r?\n/).map(x=>x.trimEnd()).join('\n').trim()
assert.equal(sha(normalized),'89881d651795063dcd41ddeb2289c588cc115fe679cb98878bf0b8ba5d29d4df')
assert.equal(sha(read('642.md')),'15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f')
const CUT=Symbol('diagnostic clock bound')
const CLOSED=1, BUY=0, SELL=1

function examine(name,phase_kind,mustEnforceDirection) {
  let time=0, stage=0, spot=3, quote=10000, position=0, direction=null
  let seenTickers=0
  const attempts=[],history=[],logs=[],events=[]
  function observedLast(i) {
    if(phase_kind==='premium' && stage===1) return i===0?2000:2040
    if(phase_kind==='discount' && stage===1) return i===0?2000:1960
    return 2000
  }
  function gateway(i,method,price,qty) {
    assert.ok(price>0 && qty>0)
    const e={time_ms:time,stage,kind:i===0?'spot':'futures',method,direction:i===0?null:direction,price,qty,accepted:true}
    if(i===1 && mustEnforceDirection) {
      const valid=method==='Buy'?['buy','closesell']:['sell','closebuy']
      e.accepted=valid.includes(direction)
    }
    attempts.push(e)
    if(!e.accepted)return null
    const id=attempts.length
    e.id=id
    if(i===0) {
      const signed=method==='Buy'?qty:-qty
      spot+=signed
      quote-=price*signed
    } else if(direction==='buy')position+=qty
    else if(direction==='sell')position-=qty
    else if(direction==='closebuy')position-=qty
    else if(direction==='closesell')position+=qty
    else assert.fail(direction)
    history[id]={Status:CLOSED,Type:method==='Buy'?BUY:SELL,Amount:qty,DealAmount:qty,Price:price}
    return id
  }
  const exchange=i=>({
    GetName:()=>i===0?'OKEX':'Futures_OKCoin',
    GetCurrency:()=>i===0?'ETH_USDT':'ETH_USD',
    GetQuoteCurrency:()=>i===0?'USDT':'USD',
    GetAccount:()=>i===0?{Stocks:spot,Balance:quote}:{Stocks:3,Balance:0},
    GetTicker:()=>{seenTickers++;return {Last:observedLast(i)}},
    GetDepth:()=>({ Bids:[{Price:observedLast(i)-.01,Amount:1000}], Asks:[{Price:observedLast(i)+.01,Amount:1000}] }),
    GetOrders:()=>[],
    GetPosition:()=>position?[{Type:position>0?0:1,Amount:Math.abs(position),ContractType:'this_week',Price:2000,Profit:0,FrozenAmount:0}]:[],
    GetOrder:id=>{events.push({kind:'status read of filled order',time_ms:time,id});return history[id]},
    CancelOrder:id=>assert.fail('The structural fixture uses immediate simulated fill: '+id),
    Buy:(p,q)=>gateway(i,'Buy',p,q),
    Sell:(p,q)=>gateway(i,'Sell',p,q),
    SetDirection:x=>{direction=x;events.push({kind:'direction',value:x,time_ms:time})},
    SetContractType:x=>events.push({kind:'contract',value:x,time_ms:time}),
    SetMarginLevel:x=>events.push({kind:'leverage',value:x,time_ms:time}),
  })
  class Clock extends Date {
    constructor(...args) {super(...(args.length?args:[Date.UTC(2019,7,1)+time]));}
    static now(){return Date.UTC(2019,7,1)+time;}
  }
  const scope=vm.createContext({
     probeSpot:exchange(0),probeFutures:exchange(1), Date:Clock,
     _C:(f,...a)=>f(...a),_CDelay:()=>null,_N:(n,d)=>Number(n.toFixed(d)),
     Log:(...a)=>logs.push({time_ms:time,content:a}),
     LogStatus:()=>null,ORDER_TYPE_BUY:BUY,ORDER_TYPE_SELL:SELL,ORDER_STATE_CLOSED:CLOSED,
     Sleep:x=>{if(time+x>120_000)throw CUT;time+=x},
     HttpQuery:url=>{
       assert.equal(url,'https://api.coinmarketcap.com/v2/ticker/825/')
       stage++
       events.push({kind:'fx request',time_ms:time,stage})
       return phase_kind==='forbidden'?read('cmc-legacy.json').toString('utf8'):JSON.stringify({data:{quotes:{USD:{price:1}}}})
     },
  },{codeGeneration:{strings:false,wasm:false}})
  vm.runInContext(source,scope,{timeout:1000})
  let termination='two work calls completed'
  try {vm.runInContext('var p=ExchangProcessor.createNew(probeSpot,probeFutures);p.init_obj();p.work();p.work();',scope,{timeout:1500})}
  catch(e) {
     if(e===CUT)termination='fixed offline bound while retrying'
     else if(phase_kind==='forbidden' && e.name==='SyntaxError')termination='captured HTTP 403 body failed JSON.parse before market data'
     else throw e
  }
  return {name,phase_kind,mustEnforceDirection,termination,time_ms:time,stage,spot,quote,position,seenTickers,attempts,events,logs}
}
const strict=examine('premium with documentation-enforcing order fixture','premium',true)
const permissive=examine('premium requests only, permissive dispatcher used to expose both calls','premium',false)
const discount=examine('discount with documentation-enforcing order fixture','discount',true)
const fail=examine('captured author-provider response','forbidden',true)
const matched=JSON.parse(read('exact-provider-oct1-case642.json'))
function exactMarketPoint(row) {
  const views=[row.spot,row.future]
  const depth=[row.spot_book,row.future_book]
  let now=matched.provider_capture_us/1000
  let count=0
  const events=[]
  class ExactClock extends Date {
    constructor(...args) { super(...(args.length?args:[now])); }
    static now(){return now}
  }
  const adapter=i=>({
    GetName:()=>i===0?'OKEX':'Futures_OKCoin',
    GetCurrency:()=>row.asset+(i===0?'_USDT':'_USD'),
    GetQuoteCurrency:()=>i===0?'USDT':'USD',
    GetAccount:()=>({Stocks:100,Balance:10000000}),
    GetTicker:()=>({Last:Number(views[i].last)}),
    GetDepth:()=>({
      Bids:[{Price:Number(depth[i].bid),Amount:Number(depth[i].bid_quantity)}],
      Asks:[{Price:Number(depth[i].ask),Amount:Number(depth[i].ask_quantity)}],
    }),
    GetOrders:()=>[],GetPosition:()=>[],
    Buy:()=>assert.fail('Exact archived CMC point should not create an opening order'),
    Sell:()=>assert.fail('Exact archived CMC point should not create an opening order'),
    SetContractType:x=>events.push({key:'contract',value:x}),
    SetMarginLevel:x=>events.push({key:'leverage',value:x}),
  })
  const vmScope=vm.createContext({A:adapter(0),B:adapter(1),Date:ExactClock,
    _C:(f,...args)=>f(...args),_CDelay:()=>null,Log:()=>null,Sleep:ms=>{now+=ms},
    HttpQuery:url=>{
      assert.equal(url,'https://api.coinmarketcap.com/v2/ticker/825/')
      assert.equal(count++,0)
      return JSON.stringify(matched.single_ticker_shaped_response_from_exact_record)
    }},{codeGeneration:{strings:false,wasm:false}})
  vm.runInContext(source,vmScope,{timeout:1000})
  const log=vm.runInContext('var p=ExchangProcessor.createNew(A,B);p.init_obj();p.work();p.logstatus;',vmScope,{timeout:1000})
  const status=JSON.parse(log.trim().slice(1,-1))[1].rows[0]
  assert.equal(status[3],'0/0/0')
  assert.equal(status[4],1.0041648564)
  assert.ok(Math.abs(status[1]-Number(row.basis))<1e-14)
  assert.deepEqual(events.map(x=>x.value),['this_week',10])
  return {asset:row.asset,basis:status[1],entry_gate:status[2],quote:status[4],counts:status[3],events}
}
const exact_market_point=matched.native_market_verified_prior_only.map(exactMarketPoint)
const choose=c=>c.attempts.filter(a=>a.kind==='futures')
assert.ok(strict.attempts[0].kind==='spot' && strict.attempts[0].method==='Buy')
assert.equal(strict.attempts[0].time_ms,0)
assert.equal(choose(strict)[0].time_ms,15000)
assert.equal(strict.events.find(x=>x.kind==='status read of filled order').time_ms,12000)
assert.ok(choose(strict).length>1 && choose(strict).every(x=>x.method==='Buy' && x.direction==='sell' && !x.accepted))
assert.ok(strict.spot>3 && strict.position===0)
assert.equal(strict.termination,'fixed offline bound while retrying')
assert.deepEqual(choose(permissive).map(o=>[o.method,o.direction]),[['Buy','sell'],['Sell','closesell']])
assert.deepEqual(choose(discount).map(o=>[o.method,o.direction]),[['Buy','buy'],['Sell','closebuy']])
assert.ok(discount.attempts.every(a=>a.accepted) && discount.position===0)
assert.equal(fail.seenTickers,0)
assert.equal(fail.attempts.length,0)
assert.ok(fail.termination.startsWith('captured HTTP 403'))
const p=process.argv[2]||'native642.json'
assert.match(p,/^[a-zA-Z0-9_-]+\.json$/)
fs.writeFileSync(path.join(__dirname,p),JSON.stringify({
  normalized_source_sha256:sha(normalized),
  label:'Structure-only, synthetic prices and immediately filled accepted orders. Real captured 403 body is a separate case. No simulated P&L.',
  cases:[strict,permissive,discount,fail],
  exact_market_single_cmc_point:exact_market_point},null,2)+'\n')
