'use strict'
const fs=require('node:fs')
const path=require('node:path')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const read=f=>fs.readFileSync(path.join(__dirname,f))
const code=read('4406.md').toString('utf8').replace(/\r\n/g,'\n').match(/^\x60{3} javascript\n([\s\S]+?)\n\x60{3}/m)[1]
assert.equal(hash(code),'bac8e31515cafdd14cb501c154fd1c213eb3782bb0c25878d1b420ba2650e29e')
assert.equal(hash(read('4406.md')),'1923b579c0e923d6514ff8ff994ab285e6e60bcaa1e45c981f90f76d5bd174bd')
const payload=JSON.parse(read('lifecycle-input4406.json'))
const {orders,candidate,marks,policy,default_settings}=payload
const t0=candidate.first.time_us
const c0=candidate.second.time_us
const instrumentKeys=['okx','binance']
const coin={okx:policy.contract_coin,binance:1}
const capital=100000
const broker=Object.fromEntries(instrumentKeys.map(k=>[k,{wallet:capital,base:0,entry:0,direction:null,liveMark:null,mi:0}]))
const newest=t=>new Date(t/1000).toISOString()
const fixture={
  ...default_settings,
  Ice_amount:payload.ice_btc,
  Amount_N:payload.ice_btc===1?0:3,
  Price_N:policy.requested_price_precision,
  Multiplier:100,
}
const BOUND=Symbol('first confirmed zero-inventory paired cycle')
const fills=[],requests=[],ledger=[],dash=[],setup=[]
let time=t0
let maxDD=0,peak=capital*2,leastFree=capital,z=0

function balances(reason) {
  const byVenue={}
  let total=0
  for(const k of instrumentKeys) {
    const bk=broker[k]
    while(bk.mi<marks[k].length && marks[k][bk.mi].t<=time)bk.liveMark=marks[k][bk.mi++]
    assert.ok(bk.liveMark && bk.liveMark.t<=time && time-bk.liveMark.t<=1_500_000)
    const mark=bk.liveMark.mark
    const val=bk.wallet+bk.base*(mark-bk.entry)
    const free=val-Math.abs(bk.base)*mark
    assert.ok(free>0)
    leastFree=Math.min(leastFree,free)
    byVenue[k]={wallet:bk.wallet,position_btc:bk.base,cost_basis:bk.entry,mark,mark_visible_at_us:bk.liveMark.t,equity:val,margin_free_1x:free}
    total+=val
  }
  peak=Math.max(peak,total)
  maxDD=Math.max(maxDD,peak-total)
  ledger.push({time_us:time,reason,total,byVenue})
}

function advance(end) {
  assert.ok(end>=time)
  const futureMarks=[...new Set(instrumentKeys.flatMap(k=>marks[k].filter(m=>time<m.t && m.t<end).map(m=>m.t)))].sort((a,b)=>a-b)
  for(const t of futureMarks){time=t;balances('market mark')}
  time=end
}

function submit(venue,side,price,amount) {
  let event=orders[requests.length]
  assert.ok(event)
  const before=time
  advance(time+policy.latency_us)
  assert.equal(time,event.accepted_us)
  assert.equal(venue,event.venue)
  assert.equal(side,event.side)
  assert.equal(price,event.limit)
  assert.equal(amount,event.requested_native_qty)
  assert.equal(broker[venue].direction,side)
  assert.ok(event.all_model_filters && price*10===Math.round(price*10))
  const mark=event.mark.mark
  const cap=event.cap
  if(venue==='okx') {
    assert.ok(cap.visible<=time && time-cap.visible<=policy.max_price_limit_age_us)
    assert.ok(side==='sell'?price>=cap.sell:price<=cap.buy)
  } else {
    assert.ok(price>=mark*.97 && price<=mark*1.03)
  }
  assert.ok(event.book.t<=time && time-event.book.t<=policy.max_book_age_us)
  let left=amount
  const id=requests.length+1
  const fillRows=[]
  const record={id,before,accepted_at:time,venue,side,price_limit:price,qty:amount,status:'closed filled',fills:fillRows}
  requests.push(record)
  const book=side==='sell'?event.book.bids:event.book.asks
  for(const [px,observedQty] of book) {
    if(side==='sell'?px<price:px>price)break
    const nowQty=Math.min(left,observedQty)
    if(nowQty<=0)continue
    const physical=Number((nowQty*coin[venue]).toFixed(8))
    const signed=side==='sell'?-physical:physical
    const led=broker[venue]
    const previous=led.base
    const prevBasis=led.entry
    const changing=previous!==0 && Math.sign(previous)!==Math.sign(signed)
    const realized=changing ? Math.min(Math.abs(previous),physical)*Math.sign(previous)*(px-prevBasis):0
    const fee=physical*px*policy.modeled_fee
    led.base=Number((previous+signed).toFixed(8))
    if(!led.base)led.entry=0
    else if(!changing)led.entry=(Math.abs(previous)*prevBasis+physical*px)/Math.abs(led.base)
    else if(Math.sign(previous)!==Math.sign(led.base))led.entry=px
    led.wallet+=realized-fee
    const piece={order_id:id,side,venue,historical_depth_visible_at_us:event.book.t,
      exchange_modeled_filled_at_us:time,price:px,native_qty:nowQty,base_qty:physical,displayed_native_quantity:observedQty,
      signed_position_before_btc:previous,signed_position_after_btc:led.base,gross_realized_usdt:realized,taker_fee_usdt:fee}
    fills.push(piece)
    fillRows.push(piece)
    left=Number((left-nowQty).toFixed(8))
    balances('limit fill '+id)
    if(!left)break
  }
  assert.equal(left,0,'complete causal fill required')
  record.timestamp_utc=newest(time)
  return id
}
function venue(venue) {
  return {
    SetContractType:x=>setup.push({venue,kind:'contract',value:x}),
    GetPosition:()=>{
      const qty=broker[venue].base
      return qty?[{Type:qty>0?0:1,Amount:Number((Math.abs(qty)/coin[venue]).toFixed(8))}]:[]
    },
    Go:method=>{
      assert.equal(method,'GetTicker')
      const q=time===t0?candidate.first:time===c0?candidate.second:null
      assert.ok(q)
      const bbo=q.book_bbo[venue]
      assert.ok(bbo[0]<=time)
      return {wait(timeout){assert.equal(timeout,2000);return {Buy:bbo[1],Sell:bbo[2]}}}
    },
    SetDirection:d=>{broker[venue].direction=d},
    Buy:(p,q)=>submit(venue,'buy',p,q),
    Sell:(p,q)=>submit(venue,'sell',p,q),
  }
}
const ctx=vm.createContext({
 ...fixture,exchanges:instrumentKeys.map(venue),_C:(fn,...values)=>fn(...values),
 _N:(n,places)=>Number(n.toFixed(places)),
 Log:()=>null,LogStatus:s=>dash.push({at:time,message:s}),
 Sleep:ms=>{
   assert.equal(ms,700)
   if(requests.length===4 && instrumentKeys.every(k=>broker[k].base===0))throw BOUND
   advance(time+ms*1000)
 },},{codeGeneration:{strings:false,wasm:false}})

balances('flat Model account balances before first source poll')
vm.runInContext(code,ctx,{timeout:1000})
try{vm.runInContext('main()',ctx,{timeout:1000});assert.fail('Expected externally bounded flat completion')}
catch(e){if(e!==BOUND)throw e}
assert.equal(setup.length,2)
assert.ok(setup.every(x=>x.value==='swap'))
assert.equal(dash.length,2)
assert.deepEqual(requests.map(x=>[x.venue,x.side]),[['okx','sell'],['binance','buy'],['binance','sell'],['okx','buy']])
assert.ok(instrumentKeys.every(v=>!broker[v].base))
const net=fills.reduce((a,x)=>a+x.gross_realized_usdt-x.taker_fee_usdt,0)
const gross=fills.reduce((a,x)=>a+x.gross_realized_usdt,0)
const fee=fills.reduce((a,x)=>a+x.taker_fee_usdt,0)
assert.ok(Math.abs(net-(ledger.at(-1).total-2*capital))<1e-8)
const out={id:4406,source_js_sha256:hash(code),market_input_sha256:hash(read('lifecycle-input4406.json')),
  assumptions:'Offline one-way net account. Authored marketable limits matched against the observed five-level book and price filters. No claim of historical private order acceptance.',
  fixture,setup,requests,ledger,dash,results:{gross,fee,net,last_time:time,full_marked_dd:maxDD,
    testing_collateral_each_venue:capital,minimum_free_margin_usdt:leastFree,closed_cohorts:1,ending_net_positions_btc:{okx:0,binance:0}}}
const target=process.argv[2]||'native4406.json'
assert.match(target,/^[a-zA-Z0-9_-]+\.json$/)
fs.writeFileSync(path.join(__dirname,target),JSON.stringify(out,null,2)+'\n')
