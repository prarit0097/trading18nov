'use strict'

const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const crypto = require('node:crypto')
const {gunzipSync, gzipSync} = require('node:zlib')
const nativeProcess = require('node:process')
const engine = require('./fmz-wasm-engine.cjs')

const read = name => fs.readFileSync(path.join(__dirname, name))
const save = (name,data) => fs.writeFileSync(path.join(__dirname,name),data)
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex')
const DAY = 86_400_000
const OFFSET = 57_600_000
const FEE = 0.0003
class Cutoff extends Error {}

function backtest(job) {
  let clock = job.begin
  let dailyIndex = job.days.findIndex(day => day[0] + DAY > clock)
  let tapeIndex = 0
  let last = null
  let held = null
  let cash = 3
  let orderIndex = 0
  let orderDirection = ''
  let open = null
  let decisionDay = -1
  let crossed = []
  const marks = []
  const states = []
  const orders = []
  const trades = []
  const cancels = []
  const bookRows = Object.values(job.books).flat()
  const consumed = new Map()
  let bookIndex = -1
  const toBar = ([Time, o, h, l, c, v]) =>
    ({Time, Open:o/10, High:h/10, Low:l/10, Close:c/10, Volume:v/10})
  const cache = job.days.map(toBar)
  let records = cache.slice(0, dailyIndex+1)
  records[records.length-1] = {Time: cache[dailyIndex].Time}
  let partial = records[records.length-1]
  let polling = 0

  function fill(order, stamp, execution, kind, witness) {
    const fee = order.qty*100/execution*FEE
    if (orderDirection === 'buy' || orderDirection === 'sell') {
      assert.equal(held, null)
      held = {Type:orderDirection === 'buy'?0:1, ContractType:'quarter', Amount:order.qty, Price:execution}
      cash -= fee
      trades.push({id:order.id, time:stamp, side:orderDirection, price:execution, qty:order.qty, fee, kind, witness})
    } else {
      assert.ok(held)
      assert.equal(order.qty, held.Amount)
      assert.equal(orderDirection, held.Type===0?'closebuy':'closesell')
      const gross = (held.Type===0?1:-1)*order.qty*100*(1/held.Price-1/execution)
      cash += gross - fee
      trades.push({id:order.id, time:stamp, side:orderDirection, price:execution, qty:order.qty, fee, gross, kind, witness})
      held = null
    }
    open = null
  }

  function marketTo(cut) {
    while (tapeIndex<job.trades.length && job.trades[tapeIndex][0]<=cut) {
      const tick=job.trades[tapeIndex++]
      last=tick
      if (open && tick[0]>open.posted) {
        const tradeSide = open.buy ? 'sell' : 'buy'
        const through = open.buy ? tick[2]<open.limit*10 : tick[2]>open.limit*10
        if (tick[4]===tradeSide && through) {
          const use = Math.min(open.qty*10-open.support,tick[3])
          open.support += use
          open.witness.push([tick[1],use])
          if (open.support === open.qty*10) fill(open,tick[0],open.limit,'maker',open.witness)
        }
      }
    }
  }
  function advance(ms) {
    const time = clock + ms
    const cut = Math.min(time,job.end-1)
    marketTo(cut)
    clock = cut
    if (time>=job.end) throw new Cutoff()
  }
  function book() {
    while (bookIndex+1<bookRows.length && bookRows[bookIndex+1][0]<=clock) bookIndex++
    const row=bookRows[bookIndex]
    assert.ok(row && row[0]<=clock && clock-row[0]<=20_000,
      'A current recorded book is required whenever source submits an order')
    return row
  }
  function admission(buy, limit, qty) {
    advance(200)
    assert.ok(qty===1 && Number.isInteger(limit))
    assert.equal(open,null)
    const data=book()
    const order={id:++orderIndex,posted:clock,buy,limit,qty,support:0,witness:[]}
    orders.push({ ...order, direction:orderDirection, lastTrade:last, bookTime:data[0] })
    const rules=data[buy?2:1]
    for (const [ticks, available] of rules) {
      if (buy ? ticks>limit*10 : ticks<limit*10) break
      const key=data[0]+':'+Number(buy)+':'+ticks
      const used=consumed.get(key)||0
      if (available-used>=qty*10) {
        consumed.set(key,used+qty*10)
        fill(order,clock,ticks/10,'taker',[data[0],ticks,available,used])
        return order.id
      }
      assert.ok(available===used, 'This scope requires one recorded level to cover a full crossing contract')
    }
    open=order
    return order.id
  }
  function candle() {
    advance(200)
    polling++
    const nowDay=Math.floor((clock-OFFSET)/DAY)*DAY+OFFSET
    if (nowDay!==partial.Time) {
      dailyIndex++
      assert.equal(cache[dailyIndex].Time,nowDay)
      partial={Time:nowDay}
      records=[...cache.slice(0,dailyIndex),partial]
      marks.push([clock, last[2], cash,held])
    }
    assert.ok(last && last[0]<=clock)
    const px=last[2]/10
    if (partial.Open===undefined) partial.Open=px
    partial.High=Math.max(partial.High??px,px)
    partial.Low=Math.min(partial.Low??px,px)
    partial.Close=px
    partial.Volume=0
    return records
  }

  global.__offlineProbe = () => {throw new Error('No online endpoints are permitted in this replay')}
  const native = engine.VCtx({
    start:'2026-09-01 00:00:00 +0000',end:'2026-09-01 01:00:00 +0000',
    period:'1h',basePeriod:'1m',exchanges:[{eid:'Futures_OKCoin',currency:'BTC_USD',stocks:3}],
  }).scope
  let scope
  const exchange={
    SetContractType(type){assert.equal(type,'quarter');return {InstrumentID:job.market}},
    SetDirection(type){assert.ok(['buy','sell','closebuy','closesell'].includes(type));orderDirection=type},
    GetRecords:candle,
    GetPosition(){advance(200);return held?[held]:[]},
    GetOrders(){advance(200);return open?[{Id:open.id}]:[]},
    Buy:(limit,qty)=>admission(true,limit,qty),
    Sell:(limit,qty)=>admission(false,limit,qty),
    CancelOrder(id){
      advance(200)
      const removed=Boolean(open?.id===id)
      cancels.push([clock,id,removed])
      if(removed) open=null
      return removed
    },
  }
  scope=vm.createContext({
    exchange,PD_LONG:0,PD_SHORT:1,
    _C:call=>call(),
    Sleep:advance,
    TA:native.TA,
    Log(value){states.push([clock,value])},
    $:{PlotLine(name,value,barTime){
      if (decisionDay!==partial.Time) {
        decisionDay=partial.Time
        crossed=[]
        marks.push([clock,last[2],cash,held])
      }
      const prev=crossed.at(-1)
      if (prev?.[0]===name && prev?.[1]===barTime) return
      crossed.push([name,barTime,value])
    }},
  })
  const decisions=[]
  vm.runInContext(job.source,scope,{timeout:8_000,contextCodeGeneration:{strings:false,wasm:false}})
  const sourceTick=scope.OnTick
  scope.OnTick=()=>{
    const prior=decisionDay
    sourceTick()
    if (prior!==decisionDay) decisions.push([decisionDay,[...crossed],scope._State,scope.preTime])
  }
  marketTo(clock)
  try {
    vm.runInContext('main()',scope,{timeout:160_000,contextCodeGeneration:{strings:false,wasm:false}})
    throw new Error('Unexpected ordinary source return')
  } catch (error) {
    if (!(error instanceof Cutoff)) throw error
  }
  return {clock,polling,decisions,states,orders,trades,cancels,marks,held,cash,terminalLast:last}
}

setTimeout(() => {
  try {
    const raw=read('4679-input.json.gz')
    const job=JSON.parse(gunzipSync(raw))
    assert.equal(sha(job.source),job.source_sha256)
    const result=backtest(job)
    const proof={input_sha256:sha(raw),source_sha256:job.source_sha256,
      worker_sha256:sha(read('replay.cjs')),engine_sha256:sha(read('fmz-wasm-engine.cjs'))}
    save(nativeProcess.argv[2],gzipSync(JSON.stringify({proof,result})))
  } catch (error) {
    save('runtime-error.txt',String(error.stack||error))
    nativeProcess.exitCode=1
  }
}, 400)
