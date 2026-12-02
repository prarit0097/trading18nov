"use strict";
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const vm = require("node:vm");

const [sourcePath, tradesPath, evidencePath, output] = process.argv.slice(2);
const read = path => fs.readFileSync(path);
const hash = buffer => crypto.createHash("sha256").update(buffer).digest("hex");
const previous = JSON.parse(read(evidencePath));
const rawSource = read(sourcePath);
const rawTrades = read(tradesPath);
assert.equal(hash(rawSource), previous.strategy.sha256);
assert.equal(hash(rawTrades), previous.book_and_trade_witnesses.signed_trade_history.sha256);
const fence = String.fromCharCode(96).repeat(3);
const [, sourceAndTail] = rawSource.toString("utf8").split(fence + " javascript");
const [source] = sourceAndTail.split(fence);
const start = Date.parse(previous.entry_book.capture_utc);
const data = JSON.parse(rawTrades).reverse();
const lastBefore = data.find(x => x.tid === "464465");
const tape = data.filter(x => Number(x.tid) > 464465);
assert.equal(tape.length, 52);
assert(tape.every((p,i) => Number(p.tid) === 464466 + i));
assert(tape.every(p => p.date * 1000 > start));
const cutoff = tape.at(-1).date * 1000;
const bestAsk = Number(previous.entry_book.best_ask_usd);
const bestBid = Number(previous.entry_book.best_bid_usd);
assert(Number(previous.entry_book.best_ask_btc) >= 1);
const BUY = 0;
const SELL = 1;
const dollars = value => value.toFixed(4);
const round4 = value => Math.trunc(Number(value.toFixed(9)) * 1e4 + 1e-8) / 1e4;
const runtime = new vm.Script(source + "\nmain()");

function replay(entry, externallyRemove = false) {
    let now = start;
    let tick = Number(lastBefore.price);
    let pointer = 0;
    let quantity = 0;
    let purchase = null;
    let active = null;
    let direction = null;
    let targetFill = null;
    const calls = [];
    const END = Symbol("stop after a logged cycle or the public tape");
    const emit = content => calls.push({utc:new Date(now).toISOString(), ...content});
    const fillConditionalEntry = opening => {
        assert(quantity === 0 && opening <= bestAsk + 0.10001);
        purchase = entry;
        quantity = 1;
        emit({event:"buy_request_and_conditional_fill", limit:dollars(opening), modeling_price:dollars(entry)});
        return "entry";
    };
    const market = {
        GetName: () => "Futures_796",
        GetRate: () => 1,
        SetContractType: value => assert.equal(value,"this_week"),
        SetMarginLevel: value => assert.equal(value,10),
        GetAccount: () => ({Stocks:1,FrozenStocks:0}),
        GetPosition: () => quantity ? [{Type:BUY,Amount:quantity,Price:purchase}] : [],
        GetTicker: () => ({Buy:bestBid,Sell:bestAsk,Last:tick}),
        SetDirection: value => { direction = value; },
        Buy: (price, amount) => {
            assert.equal(direction,"buy");
            assert.equal(amount,1);
            return fillConditionalEntry(price);
        },
        Sell: (price, amount) => {
            assert.equal(direction,"closebuy");
            assert.equal(amount,1);
            active = {price, at:now, Id:"target", Type:SELL, DealAmount:0};
            emit({event:"close_limit_intent", raw_price:dollars(price), amount});
            return active.Id;
        },
        GetOrders: () => active ? [active] : [],
        CancelOrder: id => { assert.equal(active?.Id,id); active=null; emit({event:"source_cancel"}); },
    };
    const environment = {
        exchange:market, ORDER_TYPE_BUY:BUY, ORDER_TYPE_SELL:SELL,
        OpType:0, OpAmount:1, OpMode:0, MarginLevel:10, Symbol:"this_week", Interval:1,
        SlidePrice:0.1, MaxSpace:0.5, StopProfit:0.2, StopLoss:0.1,
        ReverseRate:2, MaxLoss:10, ReverseMode:0, MinStock:0.01, SaveLocal:false,
        _N: (n, i) => Math.trunc(Number(n.toFixed(9)) * 10**i + 1e-8)/10**i,
        _C: fn => fn(), EnableLogLocal: () => {}, SetErrorFilter: () => {},
        Log: () => {}, LogStatus: () => {},
        LogProfit: () => { emit({event:"source_reports_success", still_open_btc:quantity}); throw END; },
        Sleep: elapsed => {
            now += elapsed;
            if (externallyRemove && active && now > active.at) {
                active = null;
                emit({event:"external_cancel_fixture"});
            }
            while (pointer < tape.length && tape[pointer].date*1000 <= now) {
                const clip = tape[pointer++];
                tick = Number(clip.price);
                if (active && active.at < clip.date*1000 && clip.type==="buy" && tick>active.price && Number(clip.amount)/2>=quantity) {
                    targetFill = {tid:clip.tid, print_price:clip.price, target:dollars(active.price)};
                    active = null;
                    quantity = 0;
                    emit({event:"conditional_fill_at_standing_limit", tid:clip.tid});
                }
            }
            if (now>cutoff) throw END;
        }
    };
    try { runtime.runInNewContext(environment,{timeout:4000}); }
    catch(error) { if (error !== END) throw error; }
    return {entry:dollars(entry), externally_removed_target:externallyRemove,
            source_counter:environment.Counter.s, terminal_btc:quantity,
            target_fill_counterfactual:targetFill, calls};
}

const lowest = replay(bestAsk);
const cap = replay(bestAsk+0.1);
const dropped = replay(bestAsk,true);
assert.equal(lowest.target_fill_counterfactual?.tid,"464478");
assert.equal(lowest.source_counter,1);
assert.equal(lowest.terminal_btc,0);
assert.equal(cap.target_fill_counterfactual,null);
assert.equal(cap.source_counter,0);
assert.equal(cap.terminal_btc,1);
assert.equal(dropped.target_fill_counterfactual,null);
assert.equal(dropped.source_counter,1);
assert.equal(dropped.terminal_btc,1);

const ticks = Array.from({length:11},(_,i) => {
    const entry = bestAsk + i/100;
    const target = round4(entry*1.002);
    const stop = round4(entry*0.999);
    const targetUpCent = Math.ceil(target*100-1e-9)/100;
    const firstThrough = price => tape.find(x=>x.type==="buy" && Number(x.price)>price && Number(x.amount)/2>=1)?.tid ?? null;
    return {entry:dollars(entry), stop:dollars(stop), target:dollars(target),
        first_strict_buy_through_original_limit:firstThrough(target),
        first_strict_buy_through_outward_cent:firstThrough(targetUpCent),
        stop_print:tape.find(x=>Number(x.price)<stop)?.tid ?? null};
});
assert(ticks.every(row=>row.stop_print===null));
const report = {
    strategy_id:4762,
    coverage:[[4762,"Pending · 796 target depends on execution price and order state",
        "The original source was replayed over 52 signed prints in three conditional fixtures. A buy at the snapshot ask reaches a target print. A buy at the source cap does not. An externally cancelled target also makes the source log success with the long still open. Entry/target acceptance and actual position changes remain unverified."]],
    results:[],
    evidence:{source_sha256:hash(rawSource), trades_sha256:hash(rawTrades), prior_evidence_sha256:hash(read(evidencePath))},
    observed_quotes:{utc:previous.entry_book.capture_utc, top_ask:dollars(bestAsk), top_bid:dollars(bestBid)},
    admitted_prints:tape.length, entry_limit_sensitivity:ticks, traces:[lowest,cap,dropped],
    scope:"The genuine starting book and printed Last sequence constrain order conditions. The quote-validity stub after startup has no measured execution book. Account, order acknowledgment, 0 ms entry, resting order survival, and cancellation are scenario inputs rather than observed exchange events.",
    references:["https://www.fmz.com/strategy/3648","https://www.fmz.com/digest-topic/6215","https://www.fmz.com/bbs-topic/5447"],
};
fs.writeFileSync(output,JSON.stringify(report,null,2)+"\n");
console.log(hash(read(output)),ticks.filter(t=>t.first_strict_buy_through_original_limit).length,ticks.filter(t=>t.first_strict_buy_through_outward_cent).length);
