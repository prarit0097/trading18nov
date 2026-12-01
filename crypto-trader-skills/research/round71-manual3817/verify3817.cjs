"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const vm = require("node:vm");

const hash = value => createHash("sha256").update(value).digest("hex");
const doc = fs.readFileSync("pinned.md", "utf8");
const script = doc.match(/^```[^\n]*\n([\s\S]+?)^```/m)[1];
assert.equal(hash(doc), "dad9b183165c0656ea98ee8615fffbfb4ed10873154c1482b72387c943e4c138");
assert.equal(hash(script), "9b66c1c39ad266f9cb26bad127098d4a379ec5f9d8dcdb2822cca8b294c710b3");
const configuration = {
    isReset: false, interval: 8000,
    symbolPairs: "LTC-USDT-211231|LTC_USDT,BTC-USDT-211231|BTC_USDT",
    cmdHedgeAmount: 0.1, fuMarginLevel: 5, fuMarginReservedRatio: 0.5,
    isOkexV5: true, isOKEX_V5_Simulate: false,
};
const finish = Symbol("bounded fixture finished");

function run({ name, command, futuresPosition = 0, spotPosition = 0, maximum = 1 }) {
    const orders = [];
    const positionReads = [];
    const saved = new Map();
    let now = 1_000_000;
    let polls = 0;
    let commandReads = 0;
    const venue = ({ kind, name, symbols, quotes, position }) => ({
        kind,
        OPEN_SHORT: "open short", OPEN_LONG: "open long",
        COVER_SHORT: "cover short", COVER_LONG: "cover long",
        GetName: () => name,
        getExName: () => name,
        pushSubscribeSymbol(symbol) { assert(symbols.includes(symbol)); },
        goGetAcc() {},
        getAcc() { return { Balance: 100_000, Stocks: 2, FrozenBalance: 0, FrozenStocks: 0 }; },
        goGetTickers() {},
        getTickers() {
            return symbols.map((symbol, i) => ({ originalSymbol: symbol, symbol: ["LTC", "BTC"][i], bid1: quotes[i][0], ask1: quotes[i][1] }));
        },
        getSymbolInfo(symbol) {
            assert(symbols.includes(symbol));
            return { symbol, amountPrecision: 4, pricePrecision: 2, multiplier: 1, min: 0.0001 };
        },
        setMarginLevel(symbol, value) {
            assert.equal(kind, "futures");
            assert(symbols.includes(symbol));
            assert.equal(value, configuration.fuMarginLevel);
            return true;
        },
        getFuPos(symbol) { return this.readPosition(symbol); },
        getSpPos(symbol) { return this.readPosition(symbol); },
        readPosition(symbol) {
            positionReads.push([polls, kind, symbol]);
            return symbol.startsWith("BTC") && position !== 0
                ? [{ symbol, amount: position, marginLevel: configuration.fuMarginLevel }] : [];
        },
        judgePrecision() { return 2; },
        calcProfit() { return 0; },
        calcAmount(symbol, direction, price, base) {
            assert(symbols.includes(symbol) && base > 0);
            return [base, base]; // Fixture keeps units transparent. The venue adapter is not estimated here.
        },
        goGetTrade(symbol, side, price, base) { orders.push({ poll: polls, kind, symbol, side, price, base }); },
        getTrade() { return { outcome: "request recorded" }; },
    });
    const fut = venue({ kind: "futures", name: "Futures_OKCoin", symbols: ["LTC-USDT-211231", "BTC-USDT-211231"], quotes: [[300, 301], [49_000, 49_010]], position: futuresPosition });
    const spot = venue({ kind: "spot", name: "WexApp", symbols: ["LTC_USDT", "BTC_USDT"], quotes: [[100, 101], [45_000, 45_010]], position: spotPosition });
    // The positive BTC basis is 3,990 quote units. The fixture checks order decisions only.
    const context = vm.createContext({
        ...configuration,
        exchanges: [fut, spot],
        $: {
            createBaseEx: (e, configure) => { assert(configure); return e; },
            getConfigureFunc: () => ({ Futures_OKCoin_V5: true, WexApp: true }),
        },
        _: { each: (list, fn) => list.forEach(fn) },
        PD_LONG: 0, PD_SHORT: 1,
        _G: function (key, value) { if (arguments.length > 1) saved.set(key, value); return saved.get(key); },
        _D: () => "fixture clock",
        _N: (value, digits) => Math.trunc(value * 10 ** digits) / 10 ** digits,
        Date: class { getTime() { return now; } },
        Log() {}, LogProfit() {}, LogStatus() {},
        GetCommand() { return commandReads++ === 0 ? command : null; },
        Sleep(ms) {
            now += ms;
            if (ms === configuration.interval && ++polls === maximum) throw finish;
        },
    }, { codeGeneration: { strings: false, wasm: false } });
    vm.runInContext(script, context, { timeout: 250 });
    assert.throws(() => vm.runInContext("main()", context, { timeout: 300 }), error => error === finish);
    assert.equal(commandReads, maximum);
    return { name, command, polls, positionReads: positionReads.length, orders };
}

const cases = [
    run({ name: "flat no command", command: null, maximum: 41 }),
    run({ name: "balanced inventory no command", command: null, futuresPosition: -0.1, spotPosition: 0.1 }),
    run({ name: "operator opens both legs", command: "plus:1" }),
    run({ name: "operator closes both legs", command: "cover_plus:1", futuresPosition: -0.1, spotPosition: 0.1 }),
    run({ name: "excess spot auto-reduces", command: null, futuresPosition: -0.1, spotPosition: 0.125 }),
    run({ name: "excess futures auto-reduces", command: null, futuresPosition: -0.125, spotPosition: 0.1 }),
];
assert.deepEqual(cases.map(c => c.orders.map(x => x.side)), [
    [], [], ["open short", "open long"], ["cover short", "cover long"], ["cover long"], ["cover short"],
]);
assert.equal(cases[0].positionReads, 8);
assert.deepEqual(cases[2].orders.map(o => o.price), [49_000, 45_010]);
assert.deepEqual(cases[3].orders.map(o => o.price), [49_010, 45_000]);
for (const c of cases.slice(4)) assert(Math.abs(c.orders[0].base - 0.025) < 1e-12);
fs.writeFileSync(process.argv[2] || "manual3817-receipt.json", JSON.stringify({
    source_document_sha256: hash(doc), source_script_sha256: hash(script),
    scope: "Unchanged application with explicit market and adapter stubs. Recorded requests have no fills or P&L.",
    cases,
}, null, 2) + "\n");
