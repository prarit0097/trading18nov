"use strict";

const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");

const fixture = JSON.parse(fs.readFileSync("fmex-archive-fixture.json", "utf8"));
const { ticker, depth } = fixture.venue_responses;
const tickerValues = ticker.data.ticker;
const toLevels = values => Array.from(
    {length: values.length / 2}, (_, rank) => ({Price: values[2 * rank], Amount: values[2 * rank + 1]}),
);
const orderBook = {Asks: toLevels(depth.data.asks), Bids: toLevels(depth.data.bids)};
const done = Symbol("one snapshot only");

function run(label, {positions = [], overrides = {}} = {}) {
    const calls = [];
    let orderDirection;
    const state = new Map();
    const noop = () => {};
    const params = fixture.strategy_sources[label].settings;
    const source = fs.readFileSync(label + ".js");
    assert.equal(createHash("sha256").update(source).digest("hex"), fixture.strategy_sources[label].source_sha256);

    function recordIntent(type, price, quantity) {
        assert(quantity > 0 && Number.isInteger(quantity));
        assert(price > 0 && Number.isInteger(price * 2));
        assert.equal(type, orderDirection);
        calls.push({action: "order_intent", side: type, price, quantity});
        return calls.length;
    }

    const exchange = {
        GetName: () => "Futures_FMex",
        GetLabel: () => "offline diagnostic",
        SetBase: noop,
        SetContractType: noop,
        SetMarginLevel: noop,
        GetAccount: () => ({Info: {data: {BTC: [1, 0, 0]}}}),
        GetDepth() {
            calls.push({action: "archived_L150_depth"});
            return orderBook;
        },
        GetTicker() {
            calls.push({action: "archived_ticker"});
            return {Buy: tickerValues[2], Sell: tickerValues[4]};
        },
        GetPosition: () => [],
        GetOrders: () => [],
        GetRecords: () => [],
        GetTrades: () => [],
        SetDirection: value => { orderDirection = value; },
        CancelOrder: id => { calls.push({action: "cancellation_intent", mock_id: id}); },
        Buy: (price, quantity) => recordIntent("buy", price, quantity),
        Sell: (price, quantity) => recordIntent("sell", price, quantity),
        IO(kind, method, route) {
            if (kind === "base" || kind === "extend") return true;
            if (method === "GET" && route === "/v2/market/ticker/BTCUSD_P") {
                calls.push({action: "archived_ticker"});
                return {data: ticker.data};
            }
            if (method === "GET" && route === "/v3/broker/auth/contracts/positions") {
                calls.push({action: "diagnostic_position_read"});
                return {data: {results: positions}};
            }
            if (method === "POST" && route === "/v3/contracts/orders/cancel") {
                calls.push({action: "cancel_all_intent"});
                return true;
            }
            throw Error("Unexpected offline exchange route");
        },
    };
    class ArchiveDate extends Date {
        constructor() { super(depth.data.ts); }
        static now() { return depth.data.ts; }
    }
    const context = vm.createContext({
        ...params, ...overrides, exchange, exchanges: [exchange], Date: ArchiveDate,
        _D: () => "2019-11-30 07:47:27",
        _N: (value, precision) => Math.trunc(value * 10 ** precision) / 10 ** precision,
        _G: (key, value) => value === undefined ? state.get(key) : state.set(key, value),
        _: {each: (values, fn) => values.forEach(fn), findWhere: (values, match) => values.find(value => value.price === match.price)},
        _C: (fn, ...args) => fn(...args),
        _CDelay: noop, Log: noop, LogStatus: noop, LogProfit: noop,
        Sleep(delay) {
            calls.push({action: "sleep", delay_ms: delay});
            if (delay !== 60000 || label.startsWith("35")) throw done;
        },
    }, {codeGeneration: {strings: false, wasm: false}});
    const evaluate = (program, timeout = 1000) => vm.runInContext(program, context, {timeout});
    evaluate(source.toString("utf8"));
    if (label === "10" || label === "11") evaluate("init()");
    let completion = {};
    try {
        evaluate("main()", 350);
        throw Error("Archived source unexpectedly returned");
    } catch (error) {
        completion = error === done ? {state: "one_poll_completed"} : {state: "halted", name: error.name, code: error.code ?? null, reference: /calcDepth/.test(error.message) ? "calcDepth" : null};
    }
    const result = {completion, calls, orders: calls.filter(row => row.action === "order_intent")};
    if (label === "358-pinned") {
        result.missing_runtime_values = evaluate("[typeof calcDepth, typeof depth, typeof Amount, typeof CoverProfit]");
    }
    if (label === "359-pinned") {
        result.allocation = evaluate("({candidate_grid_size: depthInfo.length, step: _N(Amount / 100, 0), scheduled_size: depthInfo.reduce((total, row) => total + row.my_amount, 0), estimated_cycle_share_ppm: depthInfo.reduce((total, row) => total + row.r, 0)})");
    }
    return result;
}

const results = {};
for (const label of ["10", "11"]) {
    const positions = [{symbol: "BTCUSD_P", direction: label === "10" ? "SHORT" : "LONG", quantity: 100}];
    results[label] = {flat: run(label), directional_100_contract_fixture: run(label, {positions})};
    for (const sample of Object.values(results[label])) {
        assert.equal(sample.completion.state, "one_poll_completed");
        assert.deepEqual(sample.calls.filter(row => row.action === "sleep").map(row => row.delay_ms), [60000, 3000]);
        assert.equal(sample.orders.length, 0);
        assert.equal(sample.calls.filter(row => row.action === "diagnostic_position_read").length, 1);
    }
}

results["358-pinned"] = run("358-pinned");
assert.equal(results["358-pinned"].completion.reference, "calcDepth");
assert.equal(results["358-pinned"].completion.name, "ReferenceError");
assert.equal(results["358-pinned"].orders.length, 0);
assert.equal(results["358-pinned"].missing_runtime_values.join(), "undefined,undefined,undefined,undefined");
results["358-legacy"] = run("358-legacy");
assert.equal(results["358-legacy"].completion.state, "one_poll_completed");
assert.deepEqual(results["358-legacy"].orders.map(row => [row.side, row.price, row.quantity]), [
    ["buy", tickerValues[2], 10], ["sell", tickerValues[4], 10],
]);

results["359-legacy"] = run("359-legacy");
assert.equal(results["359-legacy"].completion.state, "one_poll_completed");
assert.equal(results["359-legacy"].orders.length, 2);
assert(results["359-legacy"].orders.every(row => row.quantity === 10));
results["359-pinned"] = run("359-pinned");
assert.equal(results["359-pinned"].completion.code, "ERR_SCRIPT_EXECUTION_TIMEOUT");
assert.equal(results["359-pinned"].orders.length, 0);
assert.equal(results["359-pinned"].allocation.step, 0);

results["359-pinned-amount-100-control"] = run("359-pinned", {overrides: {Amount: 100}});
assert.equal(results["359-pinned-amount-100-control"].completion.state, "one_poll_completed");
assert.equal(results["359-pinned-amount-100-control"].allocation.step, 1);
fs.writeFileSync("fmex-archive-runtime.json", JSON.stringify(results, null, 2) + "\n");
