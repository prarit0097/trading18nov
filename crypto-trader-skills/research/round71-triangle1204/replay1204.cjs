'use strict'
const fs=require('node:fs')
const path=require('node:path')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const z=require('node:zlib')
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const read=p=>fs.readFileSync(path.join(__dirname,p))
const payload=read('runtime-input1204.json.gz')
const job=JSON.parse(read('job.json'))
const staged=JSON.parse(z.gunzipSync(payload))
const code=job.source
const canonical=code.split(/\r?\n/).map(s=>s.trimEnd()).join('\n').trim()
assert.equal(hash(canonical),'63a3109b8be1f6c7d04adeaed86a0592c1143d856462fbd3e8a689506dfe3aba')
assert.equal(hash(read('1204.md')),'3643778b0d91207ff548bb25b594067a545fa298245f0fd3027f1acdfe59fb36')
assert.deepEqual(staged.default_settings,job.settings)
const CUT=Symbol('end of recorded tape')
const NEED_HEDGE=Symbol('actual maker fill reached next stage')
const CLOSED=1,PENDING=0,CANCELED=2
const wire=staged.latency_us

function run(scene,active) {
  let now=scene.t0-wire
  const quote=scene.books
  const marketPrints=scene.trades[0]
  let tradeIndex=0
  const makerOrders=[], observations=[], beforeAfter=[], sourceFills=[], cancelled=[], logs=[], forwarded=[]
  const keys=[]
  let hedgeStage=false
  let equityBalance=10*scene.trigger_window.at_launch.maker_ask
  let tok=0
  const settings={...job.settings}
  if(active) {
    // Keep authored thresholds and min/max hedge quantities fixed.
    settings.runMode=1
    settings.buyMaxTakerAmount=2
    settings.pricePrecisions='8,8,8'
    settings.amountPrecisions='8,8,8'
  }
  const view=o=>({
    Id:o.id,Status:o.status,Amount:o.size,Price:o.limit,
    DealAmount:o.filled,AvgPrice:o.filled?o.paid/o.filled:0,
    Info:{cummulativeQuoteQty:o.paid,filledAmount:o.filled,filledRate:o.filled?o.paid/o.filled:0},
  })
  const liquidity=(i,t)=>quote[i].findLast(q=>q[0]<=t)
  const sourceDepth=(i,t)=> {
    const captured=liquidity(i,t)
    assert.ok(captured)
    const convert=a=>a.map(([Price,Amount])=>({Price,Amount}))
    return {Bids:convert(captured[2]),Asks:convert(captured[3]),Time:Math.floor(captured[0]/1000)}
  }
  function apply(o,take,price,time,witness) {
    assert.ok(take>0)
    o.filled+=take
    o.paid+=take*price
    tok+=take
    equityBalance-=take*price
    if(o.filled>=o.size-1e-10) o.status=CLOSED
    sourceFills.push({id:o.id, take, price,time, witness})
  }
  function advance(at) {
    if(at>scene.end)throw CUT
    assert.ok(at>=now)
    while(tradeIndex<marketPrints.length && marketPrints[tradeIndex][0]<=at) {
      const w=marketPrints[tradeIndex++]
      for(const o of makerOrders) {
        if(o.status!==PENDING || w[1]<=o.accepted || w[3]!=='sell' || w[4]>=o.limit) continue
        const amount=Math.min(o.size-o.filled,w[5])
        if(amount>0)apply(o,amount,o.limit,w[0],w)
      }
    }
    now=at
  }
  function query(fn) {advance(now+wire);return fn()}
  const base='ETH'
  const B=scene.product[0].replace(/^ETH[_-]?/,'')
  const names=scene.product.map((p,i)=>i===0?base+'_'+B:i===1?base+'_BTC':'BTC_'+B)
  function exchange(i) {
    return {
      GetName:()=>scene.names[i],
      GetCurrency:()=>names[i],
      SetPrecision:(p,q)=>keys.push([i,p,q]),
      Go:(name)=>{
        assert.equal(name,'GetDepth')
        const calledAt=now
        const ready=now+wire
        return {wait(ms){
          if(now<ready)advance(Math.min(now+ms*1000,ready))
          if(now<ready)return undefined
          const row=liquidity(i,ready)
          observations.push([i,calledAt,ready,row[0],row[2][0][0],row[3][0][0]])
          return sourceDepth(i,ready)
        }}
      },
      GetAccount:()=>({
        Balance:equityBalance-makerOrders.filter(m=>m.status===PENDING).reduce((s,o)=>s+(o.size-o.filled)*o.limit,0),
        Stocks:tok,
      }),
      Buy:(px,size)=>{
        assert.equal(i,0)
        assert.ok(active && px>0)
        assert.ok(size>1.0)
        const sent=now
        return query(()=>{
          const ask=liquidity(0,now)
          const o={id:makerOrders.length+1, limit:px,size,sent,accepted:now,book:ask,
            status:PENDING,filled:0,paid:0}
          makerOrders.push(o)
          assert.ok(equityBalance>=px*size)
          if(ask[3][0][0]<=px && ask[3][0][1]>=size) apply(o,size,ask[3][0][0],now,ask)
          return o.id
        })
      },
      Sell:(...args)=>{
        hedgeStage=true
        forwarded.push({i,args,called_at:now})
        throw NEED_HEDGE
      },
      GetOrder:id=>query(()=>view(makerOrders[id-1])),
      GetOrders:()=>query(()=>makerOrders.filter(m=>m.status===PENDING).map(view)),
      CancelOrder:(id,...why)=>{
        const sent=now
        return query(()=>{
          const first=makerOrders[id-1]
          if(first.status===PENDING)first.status=CANCELED
          cancelled.push({id,sent,effective:now,filled:first.filled,workingWasCanceled:first.status===CANCELED})
          return true
        })
      },
    }
  }
  class ArchiveDate extends Date {
    constructor(...args) {super(...(args.length?args:[Math.floor(now/1000)]))}
    static now(){return Math.floor(now/1000)}
  }
  const store=new Map()
  const ctx=vm.createContext({
    ...settings, exchanges:[0,1,2].map(exchange), Date:ArchiveDate, math:Math,
    Log:(...text)=>logs.push({at:now,text}),
    LogStatus:()=>null, LogProfit:()=>null, _N:(n,d)=>Number(Number(n).toFixed(d)),
    _D:()=>new ArchiveDate().toISOString(), _C:(f,...a)=>f(...a), _CDelay:()=>null,
    SetErrorFilter:()=>null, Chart:()=>({add(){},reset(){}}),
    _G:(k,...a)=>a.length?store.set(k,a[0]):store.get(k)??null,
    Sleep:ms=>advance(now+ms*1000), ORDER_STATE_PENDING:PENDING, ORDER_STATE_CLOSED:CLOSED,
  },{codeGeneration:{strings:false,wasm:false}})
  let reason=null, stopped=null
  vm.runInContext(code,ctx,{timeout:1000})
  try {vm.runInContext('main()',ctx,{timeout:18000})}
  catch(e) {
    if(e===CUT)reason='historical observation cutoff'
    else if(e===NEED_HEDGE)reason='entry fill emitted first hedge request'
    else {
      reason=String(e)
      assert.equal(reason,'交易对差价比例过小')
    }
    stopped=now
    if(e!==NEED_HEDGE && e!==CUT)vm.runInContext('onerror()',ctx,{timeout:1500})
  }
  assert.ok(reason && observations.length>=3)
  if (!active)assert.equal(makerOrders.length,0)
  const later=makerOrders.map(o=>{
    const low=marketPrints.find(p=>p[1]>o.accepted && p[3]==='sell' && p[4]<o.limit)
    const touch=marketPrints.find(p=>p[1]>o.accepted && p[3]==='sell' && p[4]<=o.limit)
    return {id:o.id,first_strict_witness_in_45s_clip:low??null,first_touch_in_clip:touch??null}
  })
  return {
    scene:scene.product,warmTimestamp:scene.t0,active,reason,stopped,after_error_hook:now,precision_calls:keys,
    n_book_requests:observations.length,triple_first_depth:observations.slice(0,3),triple_last_depth:observations.slice(-3),
    makerOrders,currentBaseInventory:tok,hedgeStage,forwarded,sourceFills,cancelled,later,
    logs:JSON.parse(JSON.stringify(logs))
  }
}
const data={id:1204,default_settings:job.settings,source_canonical_sha256:hash(canonical),runtime_input_sha256:hash(payload),
    cases:staged.windows.flatMap(s=>[run(s,false),run(s,true)])}
const name=process.argv[2]||'native1204.json.gz'
assert.match(name,/^[a-zA-Z0-9_-]+\.json\.gz$/)
fs.writeFileSync(path.join(__dirname,name),z.gzipSync(JSON.stringify(data)))
