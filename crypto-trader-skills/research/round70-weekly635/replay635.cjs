'use strict'
const fs=require('node:fs')
const path=require('node:path')
const vm=require('node:vm')
const zlib=require('node:zlib')
const check=require('node:assert/strict')
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const read=n=>fs.readFileSync(path.join(__dirname,n))
const file=read('635.md')
check.equal(hash(file),'e76ab9be383b1b0bf8b38f30ddb7580bb9756521272408f4daa74fdeeb5726a0')
const code=file.toString('utf8').match(/^\x60{3} javascript\r?\n([\s\S]+?)^\x60{3}/m)[1]
const staged=read('input635.json.gz')
const market=JSON.parse(zlib.gunzipSync(staged))
const params={...market.source_default_args,CType:1}
check.equal(params.OrderAmount,1)
const records=market.tape
const CLOSED=1
const CUT=Symbol('offline cutoff')

function replay(delay) {
  let now=market.start_ms, index=0, visibleIndex=0, rate=null, selected=null, leverage=null
  let position=0, boardDirection=null, order, tickerRow=null
  let settledGross=0, fee=0, basis=0, isolated=0, topupAt=null, topped=false
  let wallet=market.research_wallet_eth, latestMarket=null, peak=wallet, dd=0, ddRatio=0
  let comparisonTrigger=null, minRatio=Infinity, minMarginBuffer=Infinity
  const live=[], sides=[], marks=[], messages=[], setup=[], life=[]
  const econ={face:market.face_usd,maker:market.fee_maker_rate,taker:market.fee_taker_rate,mmr:market.mmr_sensitivity_current_tier}
  function mark(reason) {
    const last=latestMarket?.[3]/100
    check.ok(last>0)
    const unrealized=position?econ.face*(1/basis-1/last):0
    const equity=wallet+unrealized
    peak=Math.max(peak,equity)
    dd=Math.max(dd,peak-equity)
    ddRatio=Math.max(ddRatio,(peak-equity)/peak)
    let buffer=null, unadjusted=null
    if (position) {
      const requirement=(econ.mmr+econ.taker)*econ.face/last
      buffer=isolated+unrealized-requirement
      check.ok(buffer>0)
      minRatio=Math.min(minRatio,(isolated+unrealized)/requirement)
      minMarginBuffer=Math.min(minMarginBuffer,buffer)
      const originalMargin=econ.face/(basis*market.leverage_requested)
      unadjusted=originalMargin+unrealized-requirement
      if (unadjusted<=0 && !comparisonTrigger) comparisonTrigger={ms:now, print:latestMarket, buffer_eth:unadjusted}
    }
    marks.push({ms:now,reason,last_usd:last,position,wallet_eth:wallet,
      simulated_isolated_margin_eth:isolated,open_price:basis,unrealized_eth:unrealized,equity_eth:equity,buffer_eth:buffer,default_buffer_eth:unadjusted})
  }

  function fill(rec,price,taker,reason,witness) {
    check.equal(rec.status,'open')
    const q=rec.qty
    const charged=econ.face*q/price*(taker?econ.taker:econ.maker)
    let gross=0
    if (rec.role==='buy') {
      check.equal(position,0)
      position=q
      basis=price
      isolated=econ.face*q/(basis*market.leverage_requested)
      topupAt=now+market.supplemental_delay_after_entry_fill_ms
    } else {
      check.equal(rec.role,'closebuy')
      check.equal(position,q)
      gross=econ.face*q*(1/basis-1/price)
      position=0
      basis=0
      isolated=0
    }
    fee+=charged
    settledGross+=gross
    wallet+=gross-charged
    rec.status='filled'
    rec.fill={ms:now,price,taker,reason,witness,gross_eth:gross,fee_eth:charged,wallet_after_eth:wallet}
    mark('order fill')
  }

  function installSupplementalCollateral(target) {
    if (position && topupAt!==null && !topped && target>=topupAt) {
      now=topupAt
      const value=market.supplemental_isolated_margin_in_model_eth
      check.ok(wallet>=isolated+value)
      isolated+=value
      topped=true
      life.push({ms:now,type:'exogenous modeled isolated margin adjustment',increase_eth:value,margin_eth:isolated})
      mark('external collateral adjustment')
    }
  }

  function advance(target) {
    if (target>market.end_ms) throw CUT
    check.ok(target>=now)
    while(index<records.length && records[index][0]<=target) {
      const t=records[index++]
      if (t[0]<market.start_ms) {latestMarket=t;continue}
      installSupplementalCollateral(t[0])
      now=t[0]
      latestMarket=t
      if (order?.status==='open' && t[0]>order.accepted && t[4]>=order.qty) {
        const through=order.role==='buy' ? t[2]===-1 && t[3]<order.px*100 : t[2]===1 && t[3]>order.px*100
        if(through)fill(order,order.px,false,'strict subsequent opposite-side print through resting limit',t)
      }
      mark('same-contract signed trade')
    }
    installSupplementalCollateral(target)
    now=target
  }

  function rest() {
    const sent=now
    advance(now+delay)
    return sent
  }
  function submit(px,qty) {
    const sent=rest()
    check.equal(qty,1)
    check.ok(rate===1 && selected==='this_week' && leverage===10)
    if (live.length) check.equal(live.at(-1).status,'filled')
    const role=boardDirection
    check.equal(role,live.length===0?'buy':'closebuy')
    const context=role==='buy'?'startup':'stop_trigger'
    const chosen=market.book_windows[context].findLast(b=>b[0]<=now)
    check.ok(chosen && now-chosen[0]<=250,[context,now,chosen])
    const [ts,bc,ac,bs,as]=chosen
    check.ok(bc<ac)
    const id=live.length+1
    order={id,role,px,qty,sent,accepted:now,ticker_trade:tickerRow,orderbook:chosen,status:'open'}
    live.push(order)
    if (role==='buy' && ac/100<=px && as>=qty) fill(order,ac/100,true,'marketable buy at observed offer',chosen)
    if (role==='closebuy' && bc/100>=px && bs>=qty) fill(order,bc/100,true,'marketable closing sell at observed bid',chosen)
    return id
  }
  function getTicker() {
    rest()
    while(visibleIndex<records.length && records[visibleIndex][0]+delay<=now) tickerRow=records[visibleIndex++]
    check.ok(tickerRow && tickerRow[0]<=now)
    return {Last:tickerRow[3]/100}
  }
  class Clock extends Date {
    constructor(...args) {super(...(args.length?args:[now]));}
    static now(){return now;}
  }
  const exchange={
    GetName:()=> 'Futures_OKCoin',
    SetRate:n=>{rate=n;setup.push({ms:now,type:'SetRate',v:n})},
    GetAccount:()=>{rest();return {Stocks:wallet,Balance:0}},
    SetContractType:n=>{selected=n;setup.push({ms:now,type:'SetContractType',v:n})},
    SetMarginLevel:n=>{leverage=n;setup.push({ms:now,type:'SetMarginLevel',v:n})},
    SetDirection:n=>{boardDirection=n;sides.push(n)},
    GetTicker:getTicker,
    Buy:submit,
    Sell:submit,
    GetOrder:id=>{rest();const r=live[id-1];return {Status:r.status==='filled'?CLOSED:0, DealAmount:r.fill?1:0}},
  }
  const context=vm.createContext({
    ...params, exchange, Date:Clock, _G:()=> 'offline research',
    Log:(...xs)=>messages.push({ms:now,values:xs}), LogStatus:()=>null, Sleep:n=>advance(now+n),
    SetErrorFilter:()=>null,ORDER_STATE_CLOSED:CLOSED
  },{codeGeneration:{strings:false,wasm:false}})
  // Initialize the causal last trade before the first API request.
  advance(now)
  mark('startup')
  vm.runInContext(code,context,{timeout:1500,filename:'archived-635.js'})
  let after
  try {
    vm.runInContext('main()',context,{timeout:20000})
    after=now
  } catch(e) {
    if (e!==CUT) throw e
    after=null
  }
  if (position) advance(market.end_ms)
  check.deepEqual(sides,['buy','closebuy'])
  check.deepEqual(setup.map(x=>x.v),[1,'this_week',10])
  check.ok(comparisonTrigger,'default risk diagnostic needs witnessed threshold crossing')
  check.equal(live.length,2)
  check.ok(live.every(o=>o.status==='filled'))
  check.ok(topped)
  check.equal(position,0)
  check.equal(live[0].fill.taker,false)
  check.equal(live[0].fill.price,2005)
  const last=marks.at(-1)
  check.ok(last.equity_eth===wallet && after!==null)
  return {
    latency_ms:delay, startup_ms:market.start_ms,source_return_ms:after,settled_final_ms:last.ms,source_setup:setup,
    orders:live,external_margin_fixture_events:life,score:{closed:1,wins:wallet>market.research_wallet_eth?1:0,
    gross_eth:settledGross,fee_eth:fee,net_eth:settledGross-fee,absolute_last_trade_marked_drawdown_eth:dd,
    fractional_last_trade_marked_dd:ddRatio,ending_wallet_eth:wallet,ending_contract_position:position,
    minimum_collateral_buffer_eth:minMarginBuffer,minimum_margin_maintenance_multiple:minRatio},
    source_logs:messages, same_contract_last_trade_path:marks,
    unmodified_nominal_10x_no_extra_margin_counterfactual_first_below_current_tier_line:comparisonTrigger,
  }
}
const runs=market.venue_latency_ms.map(replay)
const name=process.argv[2]||'run635.json.gz'
check.match(name,/^[a-zA-Z0-9_-]+\.json\.gz$/)
const result={id:635, pinned_doc_sha256:hash(file), source_js_sha256:hash(code), staged_input_sha256:hash(staged),
  mode:'official historical weekly USD alternate and disclosed supplemental isolated margin',args:params,market:market.market,
  match_date:'2025-03-10 to 2025-03-11 UTC',runs}
fs.writeFileSync(path.join(__dirname,name),zlib.gzipSync(JSON.stringify(result)))
