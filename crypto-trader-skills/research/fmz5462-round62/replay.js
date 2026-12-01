"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const markdown = fs.readFileSync("5462.md", "utf8");
const source = markdown.match(/^``` javascript\r?\n([\s\S]+?)^```/m)[1];
const evidence = JSON.parse(fs.readFileSync("witness.json", "utf8"));
const parameters = Object.fromEntries(
    [...markdown.matchAll(/^\|(\w+)\|(true|false|-?\d+(?:\.\d+)?)\|/gm)]
        .map(([, name, value]) => [name, JSON.parse(value)])
);
assert.equal(Object.keys(parameters).length, 24);
assert.equal([...source.matchAll(/\buuid\b/g)].length, 4);
assert.equal([...source.matchAll(/\bJt\b/g)].length, 0);
const restricted = new vm.Script(source, {filename: "5462-pinned-original.js"});
const guard = new Error("Harness sample boundary");

function replay(symbol, options = {}) {
    const feeds = evidence.symbols[symbol];
    const cuts = evidence.cuts_local_timestamp_us;
    const positionRequests = [];
    const io = [];
    const startup = [];
    const direction = [];
    const sleeps = [];
    const errors = [];
    const prices = [];
    const store = new Map();
    const position = options.position || false;
    const rawWallet = options.numericBalance ? 650 : "650.00000000";
    const rawUPL = options.numericBalance ? 0 : "0.00000000";
    const combined = rawWallet + rawUPL;
    let clock = cuts[0] / 1000;
    let bookIndex = 0;
    let commandIndex = 0;
    let fence = false;
    let side = "";
    let base = "https://fapi.binance.com";
    let candleReads = 0;
    const quantity = Math.trunc(100000 / Number(feeds.trades.rows[0].price)) / 1000;
    class Clock extends Date {
        constructor(...args) { super(...(args.length ? args : [clock])); }
        static now() { return clock; }
    }
    const exchange = {
        GetName() { return options.exchange ?? "Futures_Binance"; },
        GetCurrency() { return symbol.replace("USDT", "_USDT"); },
        SetContractType(value) { startup.push(["contract", value]); },
        SetMarginLevel(value) { startup.push(["leverage", value]); },
        SetDirection(value) {
            side = value;
            direction.push(value);
        },
        SetBase(value) { base = value; },
        IO(kind, method, path, query = "") {
            io.push({clock, base, kind, method, path, query});
            assert.equal(kind, "api");
            if (method === "GET" && path === "/fapi/v1/positionSide/dual") {
                return {dualSidePosition: options.dualSide ?? true};
            }
            if (method === "POST" && path === "/fapi/v1/positionSide/dual") {
                return {code: 200, msg: "offline fixture: mode change intent"};
            }
            if (method === "GET" && path === "/fapi/v1/exchangeInfo") {
                return {symbols: [{symbol, quantityPrecision: 3}]};
            }
            if (method === "POST" && path === "/sapi/v1/futures/transfer") {
                return null; // Deliberate failure control. No successful transfer is modeled.
            }
            throw new Error("Unexpected offline IO " + path);
        },
        GetAccount() {
            return {Info: {
                totalWalletBalance: rawWallet,
                totalMarginBalance: rawWallet,
                totalUnrealizedProfit: rawUPL,
                positions: position ? [{
                    symbol, positionSide: "LONG", positionAmt: String(quantity),
                    entryPrice: feeds.trades.rows[0].price,
                    initialMargin: String(quantity * Number(feeds.trades.rows[0].price) / 20),
                    leverage: "20", unrealizedProfit: "0"
                }] : []
            }};
        },
        GetPosition() {
            return position ? [{
                Type: 0, Price: Number(feeds.trades.rows[0].price), Amount: quantity, Profit: 0
            }] : [];
        },
        GetTicker() {
            const row = feeds.trades.rows[bookIndex];
            const quote = feeds.quotes.rows[bookIndex];
            prices.push({clock, observedTrade: row.id, price: Number(row.price)});
            return {Last: Number(row.price), Sell: Number(quote.ask_price), Buy: Number(quote.bid_price)};
        },
        GetOrders() { return []; },
        GetRecords() {
            candleReads++;
            throw new Error("Default branch unexpectedly requested candles");
        },
        Sell(price, amount) {
            positionRequests.push({method: "Sell", side, price, amount, clock});
            // Do not manufacture a close or fill.
            return null;
        },
        Buy(price, amount) {
            positionRequests.push({method: "Buy", side, price, amount, clock});
            return null;
        }
    };
    const context = vm.createContext({
        ...parameters, exchange, exchanges: [exchange], Date: Clock,
        _C: (call, ...args) => call(...args),
        _D: () => new Clock().toISOString(),
        _G: function(key, value) {
            if (arguments.length === 2) {
                store.set(key, structuredClone(value));
                return;
            }
            return store.has(key) ? structuredClone(store.get(key)) : null;
        },
        _N: (value, precision = 4) => {
            const scale = 10 ** precision;
            return Math.trunc(value * scale) / scale;
        },
        Log: (...args) => {
            if (args[0] === "\u7cfb\u7edferror" && args[1] !== guard) {
                errors.push({clock, name: args[1].name, message: args[1].message,
                    call: String(args[1].stack).split("\n")[1].trim()});
            }
        },
        LogStatus() {},
        LogProfit() {},
        UUID() { throw new Error("Unexpected call to FMZ uppercase UUID"); },
        GetCommand() {
            const commands = options.commands || [];
            if (commandIndex < commands.length) return commands[commandIndex++];
            fence = true;
            throw guard;
        },
        Sleep(ms) {
            if (fence) throw guard;
            sleeps.push(ms);
            clock += ms;
            if (!ms || ms !== 10000) return;
            if (bookIndex === 2 || options.position) throw guard;
            bookIndex++;
        }
    }, {codeGeneration: {strings: false, wasm: false}});
    restricted.runInContext(context, {timeout: 500});
    let stoppedAtGuard = false;
    let terminal = null;
    try {
        vm.runInContext("main()", context, {timeout: 500});
    } catch (error) {
        if (error === guard) stoppedAtGuard = true;
        else terminal = {type: typeof error, message: String(error)};
    }
    const state = vm.runInContext("({n1, long1, doLong, doShort, mlist, uuid: typeof uuid, uppercase: typeof UUID})",
        context, {timeout: 100});
    const independentSpacing = vm.runInContext("longAddCount[0]=0; shortAddCount[0]=6; GetE(0,1)",
        context, {timeout: 100});
    const returnValue = {
        symbol, stoppedAtGuard, terminal, state, candleReads, startup, prices, errors, sleeps,
        rawWallet, rawUPL, combined, combinedIsNumeric: Number.isFinite(Number(combined)),
        transferThresholdPassed: combined > parameters.T0, io, positionRequests, direction,
        credits: {ToXh: store.get("ToXh") ?? null, ToHy: store.get("ToHy") ?? null},
        independentSpacing, expectedShortCountTierPercent: parameters.E4
    };
    return returnValue;
}

const cases = {
    defaultBTC: replay("BTCUSDT"),
    defaultETH: replay("ETHUSDT"),
    stringCollateral: replay("BTCUSDT", {position: true}),
    numericCollateralControl: replay("BTCUSDT", {position: true, numericBalance: true}),
    manualTransferNullControl: replay("BTCUSDT", {position: true,
        commands: ["\u8f6c\u5230\u5408\u7ea6:100", "\u8f6c\u5230\u73b0\u8d27:100"]}),
    positionModeControl: replay("BTCUSDT", {dualSide: false}),
    archivedOkxRejection: replay("ETHUSDT", {exchange: "Futures_OKCoin"})
};
const posted = (entry, path) => entry.io.filter(x => x.method === "POST" && x.path === path);
for (const [key, expectedQuantity] of [["defaultBTC", 0.004], ["defaultETH", 0.059]]) {
    const entry = cases[key];
    assert(entry.stoppedAtGuard);
    assert.strictEqual(entry.state.n1, expectedQuantity);
    assert(entry.state.doLong && entry.state.long1 && !entry.state.doShort);
    assert.equal(entry.state.uuid, "undefined");
    assert.equal(entry.state.uppercase, "function");
    assert.equal(entry.candleReads, 0);
    assert.equal(entry.errors.length, 3);
    assert(entry.errors.every(e => e.name === "ReferenceError" && e.message === "uuid is not defined" && e.call.includes("at Buy")));
    assert.deepEqual(entry.sleeps, [10000, 10000, 10000]);
    assert.deepEqual(entry.errors.map(e => e.clock * 1000), evidence.cuts_local_timestamp_us);
    assert.deepEqual(posted(entry, "/fapi/v1/order"), []);
}
const auto = cases.numericCollateralControl;
const string = cases.stringCollateral;
const manual = cases.manualTransferNullControl;
assert.equal(string.combined, "650.000000000.00000000");
assert(!string.combinedIsNumeric && !string.transferThresholdPassed);
assert.deepEqual(posted(string, "/sapi/v1/futures/transfer"), []);
assert.deepEqual(string.positionRequests, []);
assert.equal(auto.combined, 650);
assert(auto.transferThresholdPassed);
assert.equal(posted(auto, "/sapi/v1/futures/transfer").length, 1);
assert(posted(auto, "/sapi/v1/futures/transfer")[0].query.includes("amount=100&type=2"));
assert.deepEqual(auto.credits, {ToXh: 100, ToHy: null});
assert.equal(auto.positionRequests.length, 1);
assert.equal(auto.positionRequests[0].side, "closebuy");
assert.deepEqual(auto.errors, []);
assert.deepEqual(manual.credits, {ToXh: 100, ToHy: 100});
assert.equal(posted(manual, "/sapi/v1/futures/transfer").length, 2);
assert(posted(manual, "/sapi/v1/futures/transfer")[0].query.includes("amount=100&type=1"));
assert(posted(manual, "/sapi/v1/futures/transfer")[1].query.includes("amount=100&type=2"));
assert.equal(cases.defaultBTC.independentSpacing, 0.006);
assert.equal(posted(cases.positionModeControl, "/fapi/v1/positionSide/dual").length, 1);
assert.equal(cases.archivedOkxRejection.terminal.message, "\u8be5\u7b56\u7565\u53ea\u652f\u6301\u5e01\u5b89");
assert.deepEqual(cases.archivedOkxRejection.io, []);

const report = {
    title: "FMZ 5462 unchanged published source runtime boundary",
    version: 1,
    scope: "Compatible Binance USD-M BTCUSDT and ETHUSDT futures diagnostic on 2022-08-01. Historical market sequences were sampled in local receipt order. The publisher's original deployment symbols, account and venue state are unavailable.",
    source: evidence.source,
    author_permalink: "https://www.fmz.com/strategy/345080",
    author_permalink_response: 404,
    runtime_model: "Literal archive defaults are parsed into primitive types. A bounded no-network Node VM evaluates the unchanged published JavaScript and FMZ host surfaces are stubbed locally. Official uppercase UUID is declared for a spelling check, but lowercase uuid is not supplied. Numeric/string collateral controls are synthetic and include no genuine account information, order or cash receipt.",
    run_windows_utc: evidence.cuts_local_timestamp_us.map(us => new Date(us / 1000).toISOString()),
    market_inputs: evidence.symbols,
    parameters,
    cases,
    findings: [
        "The default long-only order path never reads candles. It calculates the first amount using the initial historical print and a quantity precision of 3, inferred from a 0.001 observed quantity grain. It fails while evaluating the lowercase uuid(16) before any raw order request. Each failure causes an authored 10-second retry.",
        "Binance's documented USD-M account totalWalletBalance and totalUnrealizedProfit are decimal strings. The unchanged source concatenates them, so a wallet of 650 plus UPL 0 bypasses the 600 threshold.",
        "At the numeric counterfactual boundary, the source records 100 in its spot-transfer ledger after a null transfer response, and its independent Coverall path calls FMZ Sell(-1, amount) after SetDirection(closebuy). Both are local intents with null responses, with no actual transfers, orders or fills.",
        "Both manual transfer branches also record 100 on a null response in the local control.",
        "The authored short spacing GetE reads the long-add count. At independent short count 6 and long count 0 it uses 0.6 percent; the archived count-six tier is 2 percent.",
        "The Jt archive parameter is never referenced by executable JavaScript. Two adjacent early recovery/break-even headings contain empty blocks, but later break-even and wear-recovery logic does exist. The automatic branch and all performance are outside this diagnostic.",
        "The long stop branch writes longAddCount[ic] in trade() while its index is ir. The branch is off by default. This is static evidence only."
    ],
    metrics: {completedTrades: null, winRate: null, grossPnl: null, netPnl: null, maxDrawdown: null},
    coverage: [[5462, "Pending - published first-order helper and original collateral settlement",
        "Three unchanged-source failures per BTCUSDT and ETHUSDT before any order API call, plus documented string-balance and null-response local controls. The archived author deployable package and verifiable position/transfer receipts are missing. No authentic settled trades or strategy statistics were measured."]],
    results: [],
    primary_references: [
        "https://www.fmz.com/syntax-guide/fun/global/uuid",
        "https://www.fmz.com/syntax-guide/fun/global/_n",
        "https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Account-Information-V2",
        "https://docs.tardis.dev/historical-data-details/binance-futures"
    ]
};

const output = process.argv[2] || "fmz-native-round62-5462-grid-failure.json";
fs.writeFileSync(output, JSON.stringify(report, null, 2) + "\n");
