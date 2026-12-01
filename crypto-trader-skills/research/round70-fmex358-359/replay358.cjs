"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const vm = require("node:vm");

const ref = "276639d2f093ece1c8d933c9368b87985cbf2fdb";
const sha = data => createHash("sha256").update(data).digest("hex");
const document = fs.readFileSync(`${ref}.md`, "utf8");
const script = document.match(/^```[^\n]*\n([\s\S]+?)^```/m)[1];
assert.equal(sha(document), "6c6ffe6dfcf7624a18226e0756e3e10ac66d64d202cfe979f64beeb59ccad43f");
assert.equal(sha(script), "9daec036d2cf298ad92e8168813d3af264424ae1f8ddf51d3bb420f0da1fbee6");
assert(!/\bcalcDepth\b/.test(script));
assert.match(document, /2019-12-09 11:15:46/);

const cpp = fs.readFileSync("cpp-ws-source.cpp", "utf8");
const adapter = fs.readFileSync("fcoin_swap.go", "utf8");
assert.match(cpp, /initiate_connect\("api\.fmex\.com", "443", "\/v2\/ws"\)/);
assert.match(cpp, /request_ticker\("btcusd_p"\)/);
assert.match(adapter, /Buy:\s*ticker\[2\]/);
assert.match(adapter, /Sell:\s*ticker\[4\]/);

function quoteRuns(html) {
    const arrays = Array.from(html.matchAll(/fmex: tick btcusd_p\s*:\s*(\[[\d.\s,E+\-]+\])/g), m => JSON.parse(m[1]));
    assert(arrays.length >= 11 && arrays.length % 11 === 0);
    for (let i = 11; i < arrays.length; i += 11) {
        assert.deepEqual(arrays.slice(i, i + 11), arrays.slice(0, 11));
    }
    assert(arrays.every(a => a.length === 11 && a[2] < a[4] && a[3] > 0 && a[5] > 0));
    return [arrays.slice(0, 5), arrays.slice(5, 10), arrays.slice(10, 11)];
}

const article = fs.readFileSync("cpp-article.html", "utf8");
const mirror = fs.readFileSync("cpp-mirror.html", "utf8");
const scenarios = quoteRuns(article);
assert.deepEqual(scenarios, quoteRuns(mirror));
const settings = {};
for (const m of document.matchAll(/^\|([A-Za-z]+)\|([^|]+)\|[^|]+\|$/gm)) {
    settings[m[1]] = Number.isNaN(Number(m[2])) ? m[2] : Number(m[2]);
}
assert.deepEqual(settings, {
    Intervel: 2, Amount: 10, HoldAmount: 100, CoverAmount: 2,
    CoverTime: 60, ProfitTime: 60, Url: "https://api.testnet.fmex.com",
});
const NOW = 200000;
const finish = Symbol("bounded observations exhausted");

function inspect(rows) {
    const calls = [];
    const active = new Set();
    let current = 0;
    let side;
    let nextId = 1;
    const add = (op, price, quantity) => {
        assert.equal(side, op);
        assert.equal(price, rows[current][op === "buy" ? 2 : 4]);
        assert.equal(quantity, settings.Amount);
        const id = nextId++;
        calls.push({ operation: op, id, result: "stub acknowledged request only", sample: current + 1, price, quantity });
        active.add(id);
        return id;
    };
    const exchange = {
        IO(op, url) { assert.equal(op, "base"); assert.equal(url, "https://api.fmex.com"); },
        SetContractType(type) { assert.equal(type, "swap"); },
        SetMarginLevel(level) { assert.equal(level, 0); },
        GetOrders() { return [...active].map(Id => ({ Id })); },
        GetPosition() { return []; },
        GetTicker() { return { Buy: rows[current][2], Sell: rows[current][4] }; },
        GetAccount() { return { Info: { data: { BTC: [1, 0, 0] } } }; },
        SetDirection(value) { side = value; },
        Buy(price, quantity) { return add("buy", price, quantity); },
        Sell(price, quantity) { return add("sell", price, quantity); },
        CancelOrder(id) {
            assert(active.delete(id));
            calls.push({ operation: "cancel", id, result: "stub acknowledged request only", sample: current + 1 });
            return true;
        },
    };
    const context = vm.createContext({
        ...settings, Url: "https://api.fmex.com", exchange,
        Date: { now: () => NOW + current * 2000 },
        _C: fn => fn(), _N: (x, n) => Math.trunc(x * 10 ** n) / 10 ** n,
        LogStatus() {}, LogProfit() {},
        Sleep(ms) {
            assert.equal(ms, 2000);
            if (current + 1 === rows.length) throw finish;
            current++;
        },
    }, { codeGeneration: { strings: false, wasm: false } });
    vm.runInContext(script, context, { timeout: 300 });
    assert.throws(() => vm.runInContext("main()", context, { timeout: 300 }), error => error === finish);
    const strategyCalls = calls.slice();
    vm.runInContext("onexit()", context, { timeout: 300 });
    assert.equal(active.size, 0);

    // Independent quote-change invariant with the quote side reset at each session.
    for (const [op, column] of [["buy", 2], ["sell", 4]]) {
        const expected = rows.map((row, i) => [i + 1, row[column]])
            .filter(([, quote], i) => i === 0 || quote !== rows[i - 1][column]);
        const requests = strategyCalls.filter(request => request.operation === op);
        assert.deepEqual(requests.map(request => [request.sample, request.price]), expected);
        for (const request of requests.slice(1)) {
            const old = requests[requests.indexOf(request) - 1];
            const canceled = strategyCalls[strategyCalls.indexOf(request) + 1];
            assert.equal(canceled.operation, "cancel");
            assert.equal(canceled.id, old.id);
        }
    }
    return {
        observations: rows.length,
        trace: calls,
        order_requests: strategyCalls.filter(c => c.operation !== "cancel").length,
        replace_cancellations: strategyCalls.filter(c => c.operation === "cancel").length,
        exit_cancellations: calls.length - strategyCalls.length,
        top_price_changes: rows.slice(1).filter((r, i) => r[2] !== rows[i][2] || r[4] !== rows[i][4]).length,
    };
}

const rankDocument = fs.readFileSync(`359-${ref}.md`, "utf8");
const rankScript = rankDocument.match(/^```[^\n]*\n([\s\S]+?)^```/m)[1];
assert.equal(sha(rankScript), "94f5e903a2fb4c4714f40a7a17c785561d95186e25a3f2e44e889af119d85c78");
assert.match(rankDocument, /^\|Amount\|10\|/m);

function rankControl(quote) {
    const [,,, topBidSize,, topAskSize] = quote;
    const book = {
        Asks: Array.from({ length: 11 }, (_, i) => ({
            Price: quote[4] + i * 0.5, Amount: i === 0 ? topAskSize : 100 + i,
        })),
        Bids: Array.from({ length: 11 }, (_, i) => ({
            Price: quote[2] - i * 0.5, Amount: i === 0 ? topBidSize : 100 + i,
        })),
    };
    const positions = [];
    let opened = 0;
    const exchange = {
        IO(op, url) { assert.equal(op, "base"); assert.equal(url, "https://api.fmex.com"); },
        SetContractType(type) { assert.equal(type, "swap"); },
        SetMarginLevel(level) { assert.equal(level, 0); },
        GetOrders() { return []; },
        GetPosition() { return []; },
        GetDepth() { return book; },
        GetAccount() { return { Info: { data: { BTC: [1, 0, 0] } } }; },
        SetDirection() {},
        Buy(price, quantity) { positions.push({ side: "buy", price, quantity }); return ++opened; },
        Sell(price, quantity) { positions.push({ side: "sell", price, quantity }); return ++opened; },
    };
    const context = vm.createContext({
        Url: "https://api.fmex.com", Amount: 10, Intervel: 2, CoverAmount: 2, CoverTime: 60, ProfitTime: 60,
        exchange, Date: { now: () => NOW }, _C: fn => fn(),
        _N: (x, n) => Math.trunc(x * 10 ** n) / 10 ** n,
        LogStatus() {}, LogProfit() {},
        Sleep(ms) { assert.equal(ms, 2000); throw finish; },
    }, { codeGeneration: { strings: false, wasm: false } });
    vm.runInContext(rankScript, context, { timeout: 300 });
    assert.throws(() => vm.runInContext("main()", context, { timeout: 300 }), error => error === finish);
    for (const [actual, side, levels] of [[positions[0], "buy", book.Bids], [positions[1], "sell", book.Asks]]) {
        const expected = levels.reduce((best, level, i) => {
            const score = (i === 0 ? 0.25 : 0.025) / (level.Amount + 10);
            return score >= best.score ? { price: level.Price, score } : best;
        }, { score: 0 });
        assert.equal(actual.side, side);
        assert.equal(actual.price, expected.price);
        assert.equal(actual.quantity, 10);
    }
    return positions;
}

const olderRankControl = scenarios.map(rows => rankControl(rows[0]));
assert(olderRankControl.every(orders => orders.length === 2));

const runs = scenarios.map(inspect);
assert.deepEqual(runs.map(r => r.order_requests), [2, 2, 2]);
assert.deepEqual(runs.map(r => r.replace_cancellations), [0, 0, 0]);
assert.deepEqual(runs.map(r => r.exit_cancellations), [2, 2, 2]);
assert.notEqual(scenarios[0][0][3], scenarios[0][1][3]);
assert.notEqual(scenarios[1][0][5], scenarios[1][1][5]);
fs.writeFileSync(process.argv[2] || "fmex358-quote-control.json", JSON.stringify({
    ref,
    strategy_document_sha256: sha(document),
    script_sha256_with_final_newline: sha(script),
    settings,
    selected_production_url: "https://api.fmex.com",
    source_artifacts_sha256: { article: sha(article), mirror: sha(mirror), cpp: sha(cpp), adapter: sha(adapter) },
    market: "FMEX BTCUSD_P inverse perpetual",
    simulated_fills: null,
    assumed_feed_clock: "Independent printed sessions and recorded row order with synthetic 2-second host callbacks. Exact venue receipt time is not carried by the article.",
    runs,
    earlier_sorting_strategy_control: {
        source_markdown_sha256: sha(rankDocument),
        source_script_sha256: sha(rankScript),
        synthetic_depth_below_public_top: true,
        two_value_helper_is_incompatible_with_later_trade_mining_body: true,
        requests: olderRankControl,
    },
}, null, 2) + "\n");
