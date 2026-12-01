'use strict'
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const zlib = require('node:zlib')
const assert = require('node:assert/strict')
const sha = require('node:crypto').createHash
const read = file => fs.readFileSync(path.join(__dirname, file))
const hash = data => sha('sha256').update(data).digest('hex')
const job = JSON.parse(read('job1101.json'))
const phase = JSON.parse(read('scope1101.json'))
const marketBytes = read('input1102.json.gz')
assert.equal(hash(marketBytes), phase.market_input_sha256)
const market = JSON.parse(zlib.gunzipSync(marketBytes))
assert.equal(hash(job.script), '9cab3994c5fc171d692e601595d51bb6f31c376c9540d9fe50ac86ef574550ea')
assert.equal(hash(read('1101.md')), '53812ea83f1f067032be2110c2989d8f4d9b91b17b94fdac0918cf8d42e562cf')
const parameters = Object.fromEntries(Object.entries(job.confirmed_param_values).filter(([k]) => !k.startsWith('$$$__cmd__$$$')))
assert.deepEqual(parameters, {
  fastMaPeriod:5, slowMaPeriod:10, interval:1000, direction:'$$$__list__$$$做多|做空',
  marginLevel:0, contractType:'swap', amount:500, closeAmount:1000, maxHoldAmount:5000,
  baseUrl:'https://api.bybit.com', runNBars:13, isCleanPosition:true, enableCommand:true,
  isTaker:true, maxSameDirKNum:3, maxOppositeDirKNum:2, isShock:false,
})
parameters.direction = 0
const boot = phase.baseline_boot_wallet_btc
const policy = phase.causal_taker_policy
const end = Symbol('predeclared forward cutoff')
const minute = 60_000_000
const getNow = t => new Date(t/1000).toISOString()
const shortLabel = key => getNow(key * 1000)

function replay(latencyMs, virtual) {
  const barsByTime = new Map(phase.earlier_public_trade_bar_prefix.map(b => [b.Time, {...b}]))
  const orders = [], fills = [], notices = [], logs = [], reads = [], chart = [], commands = []
  const closed = [], balances = [], attach = []
  let bid = new Map(market.book_before_warmup.bid)
  let ask = new Map(market.book_before_warmup.ask)
  let limitedBid = new Map(), limitedAsk = new Map()
  let b = 0, q = 0, t = 0, m = 0
  let bookSeen = null, quote = null, tape = null, mark = null
  let now = phase.first_book_processing_us
  let ready = false, dir = null, priorSnapshot = null
  let hold = 0, basis = 0, wallet = boot, realized = 0, fees = 0
  let openFees = 0, peak = boot, maxDD = 0, minimum = boot, latestBarRead = 0
  let maxMargin = 0, lowestFree = boot, lastBarStatus = -1
  const takeFee = policy.fee
  const latency = latencyMs * 1000

  function accountMark(reason) {
    assert.ok(mark && mark[0]<=now && now-mark[0]<10_000_000)
    const markPx = mark[3]
    const unrealized = hold * (hold ? (1/basis - 1/markPx) : 0)
    const equity = wallet + unrealized
    const collateral = hold / markPx / policy.collateral_leverage_envelope * (1+takeFee)
    peak = Math.max(peak,equity)
    minimum = Math.min(minimum,equity)
    maxDD = Math.max(maxDD,peak-equity)
    maxMargin = Math.max(maxMargin,collateral)
    lowestFree = Math.min(lowestFree,equity-collateral)
    assert.ok(equity>collateral)
    const row = {reason, utc_us:now, mark:markPx, mark_timestamp_us:mark[0], equity_btc:equity,
      wallet_btc:wallet, contracts:hold, entry_harmonic_usd:basis, unrealized_btc:unrealized,
      realized_gross_btc:realized, all_fees_btc:fees, initial_margin_envelope_btc:collateral}
    balances.push(row)
    return row
  }

  function advance(target) {
    assert.ok(target>=now)
    if (target>=phase.maximum_end_us) throw end
    while (true) {
      const eb = market.book[b], eq = market.quotes[q], et = market.trades[t], em = market.mark_prices[m]
      const at = Math.min(eb?.[0]??Infinity,eq?.[0]??Infinity,et?.[0]??Infinity,em?.[0]??Infinity)
      if (at>target) break
      now = at
      if (eb?.[0]===at) {
        const [,ex,recv,reset,side,price2,qty] = eb
        assert.equal(at,Math.max(ex,recv))
        if (reset) {
          bid = new Map()
          ask = new Map()
          limitedBid = new Map()
          limitedAsk = new Map()
          priorSnapshot = at
        }
        const levels = side===1 ? bid : ask
        const consumed = side===1 ? limitedBid : limitedAsk
        if (qty>0) levels.set(price2,qty)
        else levels.delete(price2)
        consumed.delete(price2)
        bookSeen = at
        b++
        continue
      }
      if (eq?.[0]===at) {
        quote = eq
        q++
        continue
      }
      if (et?.[0]===at) {
        const [,ex,recv,,p,volume] = et
        assert.equal(at,Math.max(ex,recv))
        const bucket = Math.floor(ex/minute)*minute/1000
        const price = p/2
        assert.ok(bucket<=now/1000)
        if (barsByTime.has(bucket)) {
          const bar = barsByTime.get(bucket)
          bar.High = Math.max(bar.High,price)
          bar.Low = Math.min(bar.Low,price)
          bar.Close = price
          bar.Volume += volume
        } else barsByTime.set(bucket,{Time:bucket,Open:price,High:price,Low:price,Close:price,Volume:volume})
        tape = et
        t++
        continue
      }
      assert.equal(em[0],at)
      mark = em
      m++
      if (ready) accountMark('venue mark update')
    }
    now = target
  }

  function rest() {
    const submit = now
    advance(now+latency)
    return submit
  }

  function doOrder(action, inputPrice, size) {
    const sent = rest()
    assert.equal(inputPrice,-1)
    assert.ok(Number.isInteger(size) && size>=0)
    assert.ok((action==='Buy' && dir==='buy') || (action==='Sell' && dir==='closebuy'))
    const data = {id:orders.length+1, action, direction:dir, size, input_price:inputPrice, sent_us:sent,
      accepted_us:now, staged_quote:quote, last_trade:tape, book_seen_us:bookSeen, last_snapshot_us:priorSnapshot,
      pre_inventory:hold, pre_entry:basis, fills:[], status:null}
    orders.push(data)
    if (size===0) {
      data.status='zero quantity rejected in the offline venue model'
      return null
    }

    assert.ok(quote && tape && bookSeen)
    assert.ok(now-bookSeen<=policy.max_quote_age_us && now-quote[0]<=policy.max_quote_age_us)
    const buy = action==='Buy'
    if (!buy) assert.ok(size<=hold)
    const bestB = Math.max(...bid.keys()), bestA = Math.min(...ask.keys())
    assert.ok(bestA>bestB && bestB>0)
    if (bestA!==quote[4] || bestB!==quote[3]) {
      notices.push({kind:'independent quotes and L2 top differ', order_id:data.id,bestB,bestA,quote})
    }
    assert.ok(Math.abs(bestB-quote[3])<=4 && Math.abs(bestA-quote[4])<=4)
    data.full_book_best=[bestB,bestA]
    const levels = buy ? ask : bid
    const consumed = buy ? limitedAsk : limitedBid
    const ranked = [...levels.keys()].sort((a,b) => buy ? a-b : b-a)
    const boundary = tape[4]/2 * (1+(buy?1:-1)*policy.liquidity_price_bound_from_last_trade_fraction)
    data.price_guard_usd = boundary
    let remaining = size, closeGross = 0, closePaid = 0, openingAllocated = 0
    for (const p2 of ranked) {
      const px=p2/2
      if ((buy && px>boundary) || (!buy && px<boundary)) break
      const volume=levels.get(p2)
      const already=consumed.get(p2)??0
      const qty=Math.min(remaining,volume-already)
      if (qty<=0) continue
      const paid=qty/px*takeFee
      let gross=0, initialFeePortion=0
      const preHold=hold, preBasis=basis
      if (buy) {
        basis=(hold+qty)/((hold?hold/basis:0)+qty/px)
        hold+=qty
        openFees+=paid
      } else {
        assert.ok(hold>=qty)
        gross=qty*(1/basis-1/px)
        initialFeePortion=openFees*qty/hold
        openFees-=initialFeePortion
        hold-=qty
        if (!hold) {
          basis=0
          openFees=0
        }
        closeGross+=gross
        closePaid+=paid
        openingAllocated+=initialFeePortion
      }
      realized+=gross
      fees+=paid
      wallet+=gross-paid
      remaining-=qty
      const fill={order_id:data.id, accepted_us:now, action, price: px, quantity:qty,
        level_recorded_qty:volume, level_consumed_prior:already,
        realized_gross_btc:gross, charged_fee_btc:paid, allocated_entry_fee_btc:initialFeePortion,
        pre_inventory:preHold, pre_entry:preBasis, post_inventory:hold, post_entry:basis}
      data.fills.push(fill)
      fills.push(fill)
      consumed.set(p2,already+qty)
      accountMark('filled market order fragment')
      if (remaining===0) break
    }
    data.status=remaining===0?'filled':remaining===size?'unfilled IOC':'partially filled IOC'
    data.unmatched_cancelled=remaining
    if (!buy && size!==remaining) closed.push({order_id:data.id, utc_us: now, contracts:size-remaining,
      gross_btc:closeGross, entry_fees_btc:openingAllocated, exit_fee_btc:closePaid,
      settled_net_btc:closeGross-openingAllocated-closePaid})
    return size!==remaining ? data.id : null
  }

  function RecordedDate(...args) {
    return args.length ? new Date(...args) : new Date(now/1000)
  }
  function records() {
    rest()
    const rows=[...barsByTime.values()].sort((a,b)=>a.Time-b.Time)
    assert.ok(rows.length>=10 && rows.at(-1).Time<=now/1000)
    if (latestBarRead!==rows.at(-1).Time) {
      latestBarRead=rows.at(-1).Time
      reads.push({utc_us:now,count:rows.length,partial_bar_time:shortLabel(latestBarRead),
        prior_closes:rows.slice(-11,-1).map(r=>r.Close),prev_open:rows.at(-2).Open,
        prev_close:rows.at(-2).Close})
    }
    return rows.map(row=>({...row}))
  }

  const exchange = {
    IO: (...args)=>attach.push({kind:'offline base selection',args,utc_us:now}),
    GetName: ()=> 'Futures_Bybit',
    SetTimeout: value=>attach.push({kind:'timeout',value,utc_us:now}),
    SetContractType: value=>attach.push({kind:'contract',value,utc_us:now}),
    SetMarginLevel: value=>{rest();attach.push({kind:'margin',value,utc_us:now})},
    GetPosition: ()=>{
      rest()
      return hold ? [{Type:0,Amount:hold,Price:basis}] : []
    },
    GetRecords: records,
    SetDirection: value=>{dir=value},
    Buy: (...args)=>doOrder('Buy',...args),
    Sell: (...args)=>doOrder('Sell',...args),
    GetOrders: ()=>{rest();attach.push({kind:'authored open-list check',utc_us:now});return []},
    CancelOrder: ()=>{throw new Error('All orders are authored market orders and never rest')},
  }
  const context = vm.createContext({
    ...parameters, exchanges:[exchange], IsVirtual:()=>virtual, Date:RecordedDate,
    TA:{MA:(rows,period)=>rows.map((_,i)=>i+1<period?null:
      rows.slice(i-period+1,i+1).reduce((s,x)=>s+x.Close,0)/period)},
    _C:fn=>fn(), _CDelay:value=>attach.push({kind:'C retry delay',value,utc_us:now}),
    _N:value=>Number(value), _D:()=>getNow(now), Version:()=> 'isolated recorded Bybit replay',
    Log:value=>{if (logs.at(-1)?.message!==String(value)) logs.push({utc_us:now,message:String(value)})},
    LogStatus:value=>{
      const status=JSON.parse(String(value).match(/`(.*?)`/s)[1]).rows[0]
      if (status[0]!==lastBarStatus) {
        lastBarStatus=status[0]
        commands.push({type:'status',utc_us:now,count:status[0],reported_inventory:status[1],last_closed_price:status[4]})
      }
    },
    $:{PlotRecords:()=>null,PlotLine:()=>null,
      PlotFlag:(bar,label,key)=>chart.push({utc_us:now,bar_ms:bar,label,key})},
    GetCommand:()=>{
      commands.push({type:'operator_stop_fixture',utc_us:now,value:'停止'})
      return '停止'
    },
    Sleep:ms=>advance(now+ms*1000),
  },{codeGeneration:{strings:false,wasm:false}})
  advance(phase.start_us)
  ready=true
  const opening=accountMark('boot research collateral')
  vm.runInContext(job.script,context,{timeout:1000,filename:'fmz-pinned-1101.js'})
  let termination='source returned'
  try {
    vm.runInContext('main()',context,{timeout:15000})
  } catch (e) {
    if(e!==end) throw e
    advance(phase.maximum_end_us-1)
    termination='predeclared research cutoff'
  }
  const final = accountMark('final mark')
  const globals=JSON.parse(vm.runInContext('JSON.stringify({barCnt,holdAmount,startTime,localIsShock})',context))
  assert.equal(globals.startTime,null)
  assert.ok(!logs.some(x=>x.message.startsWith('出错了')))
  assert.ok(virtual ? !chart.some(x=>x.key==='EXT') : chart.some(x=>x.key==='EXT'))
  assert.equal(commands.filter(x=>x.type==='operator_stop_fixture').length,virtual?0:1)
  if (!virtual) assert.equal(globals.barCnt,13)
  const sum=(rows,k)=>rows.reduce((a,b)=>a+b[k],0)
  return {latency_ms:latencyMs,virtual,termination,opening,final,source_final:globals,attach,chart,commands,
    source_order_requests:orders,fill_fragments:fills,settled_reduction_orders:closed,notices,reads,logs,balances,
    metrics:{opening_collateral_btc:boot, closed_orders:closed.length,
      closed_wins:closed.filter(x=>x.settled_net_btc>0).length,
      gross_closed_btc:sum(closed,'gross_btc'), net_closed_btc:sum(closed,'settled_net_btc'),
      realized_after_all_fees_btc:wallet-boot, total_fees_btc:fees, remaining_open_fees_btc:openFees,
      full_marked_pnl_btc:final.equity_btc-boot, full_marked_dd_btc:maxDD,
      maximum_margin_envelope_btc:maxMargin, minimum_free_envelope_btc:lowestFree,
      minimum_equity_btc:minimum, end_contracts:hold}}
}

const cases=policy.latency_ms.map(ms=>replay(ms,false))
const control=replay(policy.primary_latency_ms,true)
const output={id:1101,source_sha256:hash(job.script),market_input_sha256:hash(marketBytes),
  settings:parameters, alternate_phase:phase, execution:'Offline unchanged source with historical causal tape and market-book taker matching',
  cases, virtual_control:control}
const result=process.argv[2]||'receipt1101.json.gz'
assert.match(result,/^[a-zA-Z0-9_-]+\.json\.gz$/)
fs.writeFileSync(path.join(__dirname,result),zlib.gzipSync(JSON.stringify(output)))
