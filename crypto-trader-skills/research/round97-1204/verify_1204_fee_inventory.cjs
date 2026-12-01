'use strict'
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const crypto=require('node:crypto')
const block=fs.readFileSync(process.argv[2])
const sha=x=>crypto.createHash('sha256').update(x).digest('hex')
assert.equal(sha(block),'3643778b0d91207ff548bb25b594067a545fa298245f0fd3027f1acdfe59fb36')
const script=block.toString('utf8').match(/\x60{3} javascript\r?\n([\s\S]*?)\r?\n\x60{3}/)[1]
const canonical=script.split(/\r?\n/).map(line=>line.trimEnd()).join('\n').trim()
const pin='63a3109b8be1f6c7d04adeaed86a0592c1143d856462fbd3e8a689506dfe3aba'
assert.equal(sha(canonical),pin)
const price0=1800, price1=.061, price2=30000
const fixtures=[
  {case:'received_asset_fee_no_ETH_prefunding', initialETH:.999, initialBTC:0, rates:[.001,.001]},
  {case:'received_asset_fee_ETH_prefunded_BTC_unfunded', initialETH:1, initialBTC:0, rates:[.001,.001]},
  {case:'received_asset_fee_ETH_and_BTC_prefunded', initialETH:1, initialBTC:.000061, rates:[.001,.001]},
  {case:'separate_fee_asset_full_execution', initialETH:1, initialBTC:0, rates:[0,0]},
  {case:'separate_fee_asset_partial_first_hedge', initialETH:1, initialBTC:0, rates:[0,0], share1:.41},
  {case:'separate_fee_asset_partial_final_hedge', initialETH:1, initialBTC:0, rates:[0,0], share2:.65},
]
function run(f) {
  let ETH=f.initialETH, BTC=f.initialBTC, quote=0
  const events=[], orders=[], logs=[]
  const currencies=['ETH_USDT','ETH_BTC','BTC_USDT']
  function venue(i) {
    return {
      GetCurrency:()=>currencies[i],
      GetName:()=> 'Binance',
      Sell:(px,qty)=>{
        assert.equal(px,-1)
        assert.ok(i===1 || i===2)
        const free=i===1 ? ETH : BTC
        const event={leg:i, requested_gross:qty, asset_available:free, submitted:qty<=free+1e-14}
        events.push(event)
        if (!event.submitted) return null
        const traded=qty*(i===1 ? f.share1??1 : f.share2??1)
        const value=traded*(i===1 ? price1 : price2)
        event.filled=traded
        event.gross_credit=value
        event.net_credit=value*(1-f.rates[i-1])
        const id=orders.length
        orders.push({Status:traded===qty?1:2, DealAmount:traded, Info:{cummulativeQuoteQty:String(value)}})
        if (i===1) {
          ETH-=traded
          BTC+=event.net_credit
        } else {
          BTC-=traded
          quote+=event.net_credit
        }
        return id+1
      },
      GetOrder:id=>orders[id-1],
    }
  }
  const context=vm.createContext({
    math:Math, exchanges:[0,1,2].map(venue), Chart:()=>({add(){}}),
    runMode:1, minTakerAmount:1, maxTakerAmount:1,
    ORDER_STATE_PENDING:0, ORDER_STATE_CLOSED:1,
    Sleep:()=>null, Log:(...args)=>logs.push(args), LogProfit:()=>null,
    marketDepth:[{Bids:[{Price:price0,Amount:100}]},{Bids:[{Price:price1,Amount:100}]},{Bids:[{Price:price2,Amount:100}]}],
  },{codeGeneration:{strings:false,wasm:false}})
  const evaluate=source=>vm.runInContext(source,context,{timeout:1000})
  evaluate(canonical)
  const economic=1800*(1+.00075)
  evaluate('CurrencyOverturn=true')
  evaluate('RunningInfo.OpenOrders=[{Amout:1, Price:1800, RealPrice:'+economic+', TransactionTime:1}]')
  const wasTransaction=evaluate('handleOpenOrders(1840, 1827, .001, marketDepth)')
  const source=JSON.parse(evaluate('JSON.stringify(RunningInfo)'))
  return {scope:f, wasTransaction, events, transferred:{ETH,BTC,quote},
          source_tracked_open_amount:source.OpenOrders[0].Amout,
          source_profit:source.Profit,source_fee_total:source.FeeCost,source_changed:source.Changed}
}
const result=fixtures.map(run)
assert.deepEqual(result[0].events.map(x=>[x.leg,x.submitted]),[[1,false],[1,false]])
assert.equal(result[0].source_tracked_open_amount,1)
assert.deepEqual(result[1].events.map(x=>[x.leg,x.submitted]),[[1,true],[2,false],[2,false]])
assert.equal(result[1].source_tracked_open_amount,0)
assert.ok(Math.abs(result[1].transferred.BTC-.060939)<1e-14)
assert.equal(result[1].source_profit,0)
assert.deepEqual(result[2].events.map(x=>[x.leg,x.submitted]),[[1,true],[2,true]])
assert.ok(Math.abs(result[2].transferred.BTC)<1e-14)
assert.deepEqual(result[3].events.map(x=>[x.leg,x.submitted]),[[1,true],[2,true]])
assert.ok(result[3].source_profit>0)
assert.equal(result[4].source_tracked_open_amount,0)
assert.ok(Math.abs(result[4].transferred.ETH-.59)<1e-14)
assert.equal(result[5].source_tracked_open_amount,0)
assert.ok(Math.abs(result[5].transferred.BTC-.02135)<1e-14)
const report={source_pin:sha(block), normalized_js_pin:pin,
  method:'Pinned original post-maker handler x6. Explicit hypothetical spot sell inputs, separate fee asset control, public exchange fee convention, and visible account cashflow. No network/accounts/orders and no historical score.',
  controls:result}
fs.writeFileSync(process.argv[3],JSON.stringify(report,null,2)+'\n')
console.log('Verified six pinned-source post-maker controls. Failed or partially completed hedge can clear source tracked size while real base/intermediate balance remains.')

