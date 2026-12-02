const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");
const { Script } = require("node:vm");

const target = process.argv[2];
const clipMs = Number(process.argv[3] || 960000);
const plan = JSON.parse(readFileSync(join(target, "plan.json"), "utf8"));
const document = readFileSync(join(target, "4807.md"));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
assert.equal(sha(document), "ad0bc27bd7f17da91b102207736ded174081ddccd08b749997f70094242df436");
const source = document.toString("utf8").match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(sha(source), "49011090fefe430b2c37c522b7637b4af8849c1d482a6e6f864a5342f8607434");
const parameters = { jizhun: 1, fanwei: 5, maxliang: 0.5, xianbijia: 6000, lirun: 1, zhanghushu: 12 };
const initial = { Balance: 15000, Stocks: 2, FrozenBalance: 0, FrozenStocks: 0 };
const timing = { account: [30, 80], openOrders: 65, depth: [10, 120], directAcknowledgment: 170 };
const stopTime = plan.start_ms + Math.min(clipMs, plan.window_ms);
const venueNames = ["HTX", "OKX"];
const paths = venueNames.map(v => join(target, v.toLowerCase() + ".ndjson"));
const tapes = paths.map(file => readFileSync(file,"utf8").split("\n").slice(0,-1)
    .filter(Boolean).map(JSON.parse).filter(x => x.kind === "depth" && x.receive_ms < stopTime));
assert.ok(tapes.every(t => t.length > 0 && t[0].receive_ms <= plan.start_ms));
const positions = [-1, -1];
const chosen = [null,null];
const orders = [];
const stop = Symbol("bounded successor-market replay");
let clock = plan.start_ms;
let stopReason = "";
let loopsStarted = 0;
let cyclesWithPairedBooks = 0;
let clockCutoffs = 0;
let maxFreshness = 0;
let maxClockDistance = 0;
let selectedClock = null;

function terminate(reason) {
    stopReason = reason;
    throw stop;
}
function advance(ms) {
    clock = Math.max(clock,ms);
    if (clock >= stopTime) {
        clockCutoffs++;
        terminate("configured end");
    }
}
function book(slot, available) {
    const tape = tapes[slot];
    while (positions[slot]+1 < tape.length && tape[positions[slot]+1].receive_ms <= available) positions[slot]++;
    assert.ok(positions[slot] >= 0);
    const row = tape[positions[slot]];
    const age = available - row.receive_ms;
    if (age > 3000) terminate("book older than 3 seconds at decision time");
    maxFreshness = Math.max(maxFreshness, age);
    chosen[slot] = row;
    const levels = values => values.map(([p,s]) => ({ Price: Number(p), Amount: Number(s) }));
    const result = { Bids: levels(row.data.bids), Asks: levels(row.data.asks) };
    assert.ok(result.Bids.length && result.Asks.length && result.Bids[0].Price <= result.Asks[0].Price);
    return result;
}
function ticket(slot, method, price, size, asynchronous) {
    orders.push({ venue:venueNames[slot], method, price, size, asynchronous, modeledRequestMs:clock });
    assert.ok(Number.isFinite(price) && price > 0 && Number.isFinite(size) && size > 0);
    if (!asynchronous) {
        selectedClock = clock;
        terminate("first paired order intent; admission and fills unresolved");
    }
    return { wait() { throw new Error("intent-only test attempted to consume order status"); } };
}
function createMarket(slot) {
    return {
        GetName() { return venueNames[slot]; },
        GetDepth() { return book(slot,clock); },
        GetOrders() { advance(clock + timing.openOrders); return []; },
        Buy(price,size) { return ticket(slot,"Buy",price,size,false); },
        Sell(price,size) { return ticket(slot,"Sell",price,size,false); },
        Go(method,...args) {
            if (method === "Buy" || method === "Sell") return ticket(slot,method,args[0],args[1],true);
            assert.ok(method === "GetAccount" || method === "GetDepth");
            if (slot === 0 && method === "GetAccount") loopsStarted++;
            const available = clock + (method === "GetAccount" ? timing.account[slot] : timing.depth[slot]);
            return { wait() {
                advance(available);
                if (method === "GetAccount") return {...initial};
                const depth = book(slot,available);
                if (slot === 1) {
                    cyclesWithPairedBooks++;
                    maxClockDistance = Math.max(maxClockDistance,Math.abs(chosen[0].receive_ms-chosen[1].receive_ms));
                }
                return depth;
            } };
        }
    };
}
try {
    new Script(source + "\nmain();", { filename:"pinned-fmz-4807.js" }).runInNewContext({
        ...parameters, exchanges:[createMarket(0),createMarket(1)],
        Date:class extends Date { constructor(...args) { super(...(args.length ? args : [clock])); } },
        Sleep(ms) { advance(clock+ms); }, Log() {},
        _N(value,digits) { return Math.trunc((value+1e-10)*10**digits)/10**digits; },
    }, { timeout:3000, contextCodeGeneration:{ strings:false, wasm:false } });
    assert.fail("unbounded source returned unexpectedly");
} catch(error) {
    if (error !== stop) throw error;
}
assert.equal(orders.length, selectedClock === null ? 0 : 2);
const used = chosen.map(row => row && ({
    issuerMs: Number(row.data.event_ms ?? row.data.ts), receiveMs:row.receive_ms,
    topBid:row.data.bids[0].slice(0,2), topAsk:row.data.asks[0].slice(0,2),
}));
const report = {
    strategy_id:4807, documentSha256:sha(document), sourceSha256:sha(source),
    scope:"Read-only source decision diagnostic with exact original source, live public market data",
    window:{ startMs:plan.start_ms,endMs:stopTime,timingModel:timing },
    config:{ parameters, fundedFixtureByVenue:initial },
    availableSnapshots:tapes.map(t=>t.length), clockCutoffs, loopsStarted, cyclesWithPairedBooks,
    maxFreshnessMs:maxFreshness, maxSelectedBookReceiveDistanceMs:maxClockDistance,
    lastSelectedBooks:used, stopReason, clock, orders, results:[],
};
writeFileSync(join(target, "decision-replay.json"), JSON.stringify(report,null,2)+"\n");
console.log(JSON.stringify({cyclesWithPairedBooks,stopReason,orders}));
