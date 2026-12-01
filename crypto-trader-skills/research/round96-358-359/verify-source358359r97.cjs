const fs = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const fetchJson = (name) => JSON.parse(fs.readFileSync(name, 'utf8'))
const fixtures = fetchJson('fixtures358359r97.json')
const side = (row) => Object.fromEntries(Array.from({length: row.length / 2}, (_, i) => [row[i*2], row[i*2+1]]))
const snapshot = fixtures.book.initial
const delta = fixtures.book.update
assert.equal(snapshot.seq, delta.pre_seq)
const merge = (p, u) => Object.fromEntries(Object.entries({...side(p), ...side(u)}).filter(([, v]) => v))
function book(asks,bids) {
    const levels = (xs, order) => Object.entries(xs).map(([Price, Amount]) => ({Price:Number(Price),Amount})).sort((a,b)=>order*(a.Price-b.Price))
    return {Asks: levels(asks,1), Bids: levels(bids,-1)}
}
const initial = book(side(snapshot.asks), side(snapshot.bids))
const updated = book(merge(snapshot.asks, delta.asks), merge(snapshot.bids, delta.bids))
assert.deepEqual([initial.Asks.length, initial.Bids.length, updated.Asks.length, updated.Bids.length], [2,3,5,3])
const defaults = {'358-pinned': {MaxAmount:1000, CoverCost:0.25, Fee:0.05, PeriodTradeBack:0.0001, Intervel:2, ProfitTime:60, Url:'https://api.testnet.fmex.com'}, '359-pinned': {Amount:10, CoverProfit:-10, Intervel:2, ProfitTime:60, Url:'https://api.fmextest.net'}, '359-legacy': {Amount:10, CoverAmount:2, CoverTime:60, Intervel:2, ProfitTime:60, Url:'https://api.testnet.fmex.com'}}
function run(name, commands, added = {}) {
    const state = new Map()
    const calls = []
    const exchange = {
        SetBase(url) {},
        SetContractType(value) {},
        SetMarginLevel(value) {},
        IO(key,value) {},
        GetName() { return 'Futures_FMex' },
        GetAccount() { return { Info: {data:{BTC:[1,0,0]}}} },
        GetOrders() { return [] },
        CancelOrder(id) { calls.push(['CancelOrder', id]) },
        SetDirection(direction) {},
        Buy(price,size) { calls.push(['Buy',price,size]); return calls.length },
        Sell(price,size) { calls.push(['Sell',price,size]); return calls.length },
    }
    const sandbox = vm.createContext({
        ...defaults[name],
        ...added,
        _D: () => '2020-02-04 02:11:00',
        _N: (v,p) => Math.trunc(v * 10 ** p) / 10 ** p,
        _G: (k,v) => v === undefined ? state.get(k) : state.set(k,v),
        _: {findWhere: (xs, sample) => xs.find(x=>x.price===sample.price)},
        Log() {},
        exchange,
    }, {codeGeneration:{strings:false,wasm:false}})
    const source = fs.readFileSync(name + '.js','utf8')
    const apply = (line) => vm.runInContext(line,sandbox,{timeout:200})
    apply(source)
    const results = {}
    for (const [key, command] of Object.entries(commands)) {
        try {
            const output=apply(command)
            results[key]={value:output===undefined ? 'undefined' : output}
        } catch(error) {
            results[key]={error:error.message, error_code:error.code||null}
        }
    }
    return {results,calls}
}
try {
    const pinned358 = run('358-pinned', {default_onTick:'onTick()', depth_type:'typeof depth', calc_depth_type:'typeof calcDepth', amount_type:'typeof Amount', cover_profit_type:'typeof CoverProfit'});
    assert.match(pinned358.results.default_onTick.error,/calcDepth is not defined/)
    assert.equal(pinned358.results.depth_type.value,'undefined')
    assert.equal(pinned358.results.amount_type.value,'undefined')
    assert.equal(pinned358.results.cover_profit_type.value,'undefined')
    assert.equal(pinned358.calls.length,0)
    const old = run('359-legacy',{native_before:'calcDepth(book0)',native_after:'calcDepth(book1)'},{book0:initial,book1:updated})
    const modern = run('359-pinned',{native_before:'depth=book0;calcDepth()',native_after:'depth=book1;calcDepth()'},{book0:initial,book1:updated})
    for (const test of [old,modern]) for (const x of Object.values(test.results)) assert.match(x.error,/reading 'Price'|reading 'Amount'/)
    assert.equal(old.calls.length+modern.calls.length,0)
    const gapped = {Asks:Array.from({length:16},(_,i)=>({Price:i===0?9291.5:9292+(i-1)*0.5+0.5,Amount:i===0?48417:100000})), Bids:Array.from({length:16},(_,i)=>({Price:9291-i*0.5,Amount:i===0?28800:100000}))}
    const defaultFull = run('359-pinned',{native_logic_on_synthetic_full_depth:'depth=full;onTick()'},{full:gapped})
    assert.equal(defaultFull.results.native_logic_on_synthetic_full_depth.error_code,'ERR_SCRIPT_EXECUTION_TIMEOUT')
    assert.equal(defaultFull.calls.length,0)
    const oldShape = run('359-legacy',{helper_results:'calcDepth(full)'},{full:gapped})
    const altered = run('359-pinned',{
        helper_result:'depth=full;calcDepth()',
        allocation:'calcAmount(); ({grid_levels:depthInfo.length, first_30_buy_levels:depthInfo.slice(0,30).filter(x=>x.side==="buy").length, scheduled_size:depthInfo.reduce((s,x)=>s+x.my_amount,0), per_side_factor:factors.reduce((a,b)=>a+b,0), allocated_empty_prices:depthInfo.filter(x=>!x.amount&&x.my_amount).length})',
        submit:'makeOrders(); ({avg_efficiency, largest_tracked_buy:ordersInfo.buy.reduce((a,b)=>Math.max(a,b.amount),0), issued_contracts:ordersInfo.buy.concat(ordersInfo.sell).reduce((s,o)=>s+o.amount,0), ui_simulated_candidate_points:depthInfo.reduce((s,x)=>s+x.r,0), same_per_level_policy_normalization:depthInfo.reduce((s,x)=>s+x.r,0)*2})',
    },{full:gapped,Amount:100})
    assert.equal(oldShape.results.helper_results.value.length,2)
    assert.equal(altered.results.helper_result.value,'undefined')
    assert.equal(altered.results.allocation.value.grid_levels,31)
    assert.equal(altered.results.allocation.value.first_30_buy_levels,14)
    assert.equal(altered.results.allocation.value.scheduled_size,101)
    assert.equal(altered.results.allocation.value.allocated_empty_prices,1)
    assert.ok(Math.abs(altered.results.allocation.value.per_side_factor-0.5)<1e-12)
    fs.writeFileSync('execution358359r97.json',JSON.stringify({
        native_documented_depth:{initial, updated, elapsed_ms:delta.ts-snapshot.ts},
        exact_original_358:pinned358, exact_legacy_359_book_input:old, exact_original_359_book_input:modern,
        deliberately_synthetic_depth_diagnostic:{description:'Public BTCUSD_P top only, no authored strategy admission or score. Every deeper row here is synthetic.', gapped, defaultFull, oldShape, altered},
    },null,2)+'\n')
} catch(error) {
    fs.writeFileSync('errors358359r97.txt',error.stack)
    process.exitCode=1
}

