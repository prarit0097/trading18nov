"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const dataDirectory = process.argv[3] || ".";
const dataText = file => fs.readFileSync(path.join(dataDirectory, file), "utf8");
const doc = fs.readFileSync("4420.md", "utf8");
const source = doc.match(/^``` javascript\r?\n([\s\S]+?)^```/m)[1];
const pinned = JSON.parse(fs.readFileSync("pinned-catalog.json", "utf8"));
const manifest = JSON.parse(dataText("market-manifest.json"));
const parameters = Object.fromEntries(
    [...doc.matchAll(/^\|(\w+)\|(true|false|-?\d+(?:\.\d+)?)\|/gm)].map(([, key, value]) => [key, JSON.parse(value)])
);
assert.equal(Object.keys(parameters).length, 24);
const program = new vm.Script(source, {filename: "4420-pinned-original.js"});
const symbols = Object.keys(manifest.markets);
const tapes = Object.fromEntries(symbols.map(symbol => [
    symbol, dataText(symbol + "-tape.jsonl").trimEnd().split("\n").map(line => JSON.parse(line))
]));
const funding = Object.fromEntries(symbols.map(symbol => [
    symbol, manifest.markets[symbol].funding_history.rows.filter(row => row.fundingTime < 1000 *
        (manifest.start_utc_second + manifest.second_count))
]));
const start = manifest.start_utc_second * 1000 + 60000;
const tapeEnd = (manifest.start_utc_second + manifest.second_count - 1) * 1000;
const date = new Date(start).toISOString().slice(0, 10);
const STOP = new Error("Offline research boundary");
const leverage = parameters.M;

function simulate({numeric = false, openingCash = 500, control = "", rate = 0.0005} = {}) {
    let now = start;
    let wallet = openingCash;
    let realizedGross = 0;
    let spentFees = 0;
    let paidFunding = 0;
    let nextID = 1;
    let markGateMin = Infinity;
    let maximumNotional = 0;
    let maximumPositionAdversity = 0;
    let base = "https://fapi.binance.com";
    let loops = 0;
    let fatal = null;
    const closed = [];
    const fills = [];
    const globalMemory = new Map();
    const accountIo = [];
    const position = Object.fromEntries(symbols.map(symbol => [symbol, null]));
    const maxDrawdown = {gross: 0, fee: 0, net: 0, netPct: 0};
    const peaks = {gross: openingCash, fee: openingCash, net: openingCash};
    const fundingIndex = Object.fromEntries(symbols.map(symbol => [
        symbol, funding[symbol].findIndex(row => row.fundingTime > start)
    ]));
    const fundingReceipts = [];
    const orderRejections = [];
    const controls = [];
    const startup = [];
    let ending = false;
    let initialRead = [];
    let leastBookSizeRatio = Infinity;
    let highestBookAgeMs = 0;
    let largestTapeGapMs = {last: 0, mark: 0, quote: 0};
    let candleReads = 0;
    const tick = (symbol, when = now) => {
        const window = Math.floor(when / 1000) - manifest.start_utc_second;
        const row = tapes[symbol][window];
        assert(row, "Missing causal market row in " + symbol + " at " + when);
        for (const [ts, label] of [[row[0], "last"], [row[3], "quote"], [row[6], "mark"]]) {
            assert(ts <= when * 1000);
            largestTapeGapMs[label] = Math.max(largestTapeGapMs[label], when - ts / 1000);
        }
        return row;
    };
    const unrealized = (symbol, at = now) => position[symbol]
        ? position[symbol].quantity * (tick(symbol, at)[7] - position[symbol].average) : 0;
    const exposure = () => symbols.reduce((sum, symbol) =>
        sum + (position[symbol] ? tick(symbol)[7] * position[symbol].quantity : 0), 0);

    function valuation() {
        const up = symbols.reduce((sum, symbol) => sum + unrealized(symbol), 0);
        const notional = exposure();
        maximumNotional = Math.max(maximumNotional, notional);
        for (const symbol of symbols) {
            if (position[symbol]) {
                maximumPositionAdversity = Math.max(maximumPositionAdversity,
                    1 - tick(symbol)[7] / position[symbol].average);
            }
        }
        // Higher than a 1% maintenance rate across both small linear positions.
        markGateMin = Math.min(markGateMin, wallet + up - 0.02 * notional);
        assert(markGateMin > 0, "Replayed account passed conservative liquidation boundary");
        const current = {
            gross: openingCash + realizedGross + up,
            fee: openingCash + realizedGross + up - spentFees,
            net: wallet + up
        };
        for (const measure of Object.keys(current)) {
            peaks[measure] = Math.max(peaks[measure], current[measure]);
            const loss = peaks[measure] - current[measure];
            maxDrawdown[measure] = Math.max(maxDrawdown[measure], loss);
            if (measure === "net") maxDrawdown.netPct = Math.max(maxDrawdown.netPct, loss / peaks.net);
        }
        return current;
    }

    function advance(to) {
        for (const symbol of symbols) {
            const rows = funding[symbol];
            while (fundingIndex[symbol] >= 0 && fundingIndex[symbol] < rows.length &&
                rows[fundingIndex[symbol]].fundingTime <= to) {
                const row = rows[fundingIndex[symbol]++];
                if (!position[symbol]) continue;
                const mark = Number(row.markPrice) || tick(symbol, row.fundingTime)[7];
                const cost = position[symbol].quantity * mark * Number(row.fundingRate);
                wallet -= cost;
                paidFunding += cost;
                position[symbol].funding += cost;
                fundingReceipts.push({symbol, timestamp: row.fundingTime, rate: row.fundingRate, mark,
                    markDerivedFromTape: !Number(row.markPrice), quantity: position[symbol].quantity, cost});
            }
        }
        now = to;
        valuation();
    }

    function order(symbol, direction, method, price, quantity) {
        assert.equal(price, -1);
        assert.equal(method, direction === "buy" ? "Buy" : "Sell");
        assert(["buy", "closebuy"].includes(direction), "Long-only archive defaults advanced an unexpected side");
        assert(Number.isFinite(quantity) && quantity >= 0.001 - 1e-12);
        assert(Math.abs(quantity * 1000 - Math.round(quantity * 1000)) < 1e-7, "Amount not on historical quantity grain");
        const row = tick(symbol);
        const decision = {symbol, direction, method, requestAt: now, quantity,
            decisionTradeAt: row[0], decisionTradePrice: row[1], decisionTradeId: row[2],
            quoteAt: row[3], quotedAsk: row[4], quotedBid: row[5], markAt: row[6], mark: row[7], depthAt: row[8]};
        if (control && (!numeric || direction === "closebuy")) {
            controls.push(decision);
            return null;
        }
        assert(row[8] <= now * 1000);
        const spread = row[9] - row[11];
        const age = now - row[8] / 1000;
        assert(spread >= 0 && age < 1000, "Depth stale, crossed, or missing at a source order");
        const buying = direction === "buy";
        const head = buying ? 9 : 11;
        const totalDisplayed = [0, 1, 2, 3, 4].reduce((sum, level) => sum + (row[head + 4 * level + 1] || 0), 0);
        assert(totalDisplayed >= quantity, "Insufficient recorded near-book depth, with no extrapolation permitted");
        let remaining = quantity;
        let quote = 0;
        const execution = [];
        for (let level = 0; level < 5 && remaining > 1e-12; level++) {
            const i = head + 4 * level;
            const take = Math.min(remaining, row[i + 1] || 0);
            if (take === 0) continue;
            quote += take * row[i];
            remaining -= take;
            execution.push({price: row[i], quantity: take});
        }
        const averageFill = quote / quantity;
        assert(buying ? averageFill >= row[9] : averageFill <= row[11]);
        leastBookSizeRatio = Math.min(leastBookSizeRatio, totalDisplayed / quantity);
        highestBookAgeMs = Math.max(highestBookAgeMs, age);
        const fee = quote * rate;
        const current = position[symbol];
        if (buying) {
            assert(quote >= 5, "Historical minimum notional not met");
            const currentUsed = exposure() / leverage;
            const accountEquity = wallet + symbols.reduce((sum, s) => sum + unrealized(s), 0);
            if (accountEquity < currentUsed + quote / leverage + fee) {
                orderRejections.push({...decision, reason: "modeled insufficient collateral"});
                return null;
            }
            if (current) {
                current.average = (current.average * current.quantity + quote) / (current.quantity + quantity);
                current.quantity += quantity;
                current.fees += fee;
                current.turnover += quote;
                current.legs++;
            } else {
                position[symbol] = {opened: now, quantity, average: averageFill, fees: fee,
                    turnover: quote, funding: 0, legs: 1};
            }
        } else {
            assert(current && Math.abs(current.quantity - quantity) < 1e-9, "Source close was not a full long cohort");
            const gross = quote - current.average * quantity;
            const fees = current.fees + fee;
            closed.push({symbol, opened: current.opened, closed: now, quantity, firstOrAverageBuy: current.average,
                sell: averageFill, gross, fees, afterFees: gross - fees, funding: current.funding,
                net: gross - fees - current.funding, legs: current.legs, turnover: current.turnover + quote});
            realizedGross += gross;
            wallet += gross;
            position[symbol] = null;
        }
        wallet -= fee;
        spentFees += fee;
        fills.push({...decision, id: nextID, execution, fill: averageFill, fee, bookAgeMs: age,
            recordedDepthRatio: totalDisplayed / quantity});
        valuation();
        return nextID++;
    }

    function buildExchange(symbol) {
        let direction;
        return {
            SetContractType(kind) { assert.equal(kind, "swap"); },
            SetMarginLevel(value) { assert.equal(value, leverage); startup.push({symbol, leverage: value}); },
            GetCurrency() { return symbol.replace("USDT", "_USDT"); },
            GetName() { return "Futures_Binance"; },
            SetDirection(value) { direction = value; },
            SetBase(value) { base = value; },
            GetOrders() { return []; },
            IO(kind, verb, path, params) {
                assert.equal(kind, "api");
                accountIo.push({time: now, base, verb, path, params});
                if (verb === "GET" && path === "/fapi/v1/exchangeInfo") {
                    return {symbols: symbols.map(symbol => ({symbol, quantityPrecision: 3}))};
                }
                if (verb === "GET" && path === "/fapi/v1/positionSide/dual") return {dualSidePosition: true};
                if (verb === "POST" && path === "/sapi/v1/futures/transfer") {
                    assert(control, "String-balance production-like case attempted an unexpected transfer");
                    return null;
                }
                throw new Error("Unexpected offline I/O request: " + path);
            },
            GetAccount() {
                const upl = symbols.reduce((sum, s) => sum + unrealized(s), 0);
                const amount = value => numeric ? value : value.toFixed(8);
                return {Info: {
                    totalWalletBalance: amount(wallet), totalUnrealizedProfit: amount(upl),
                    totalMarginBalance: amount(wallet + upl),
                    positions: symbols.filter(s => position[s]).map(s => ({
                        symbol: s, positionSide: "LONG", positionAmt: String(position[s].quantity),
                        entryPrice: String(position[s].average), leverage: String(leverage),
                        unrealizedProfit: String(unrealized(s)),
                        initialMargin: String(position[s].quantity * tick(s)[7] / leverage)
                    }))
                }};
            },
            GetTicker() {
                const frame = tick(symbol);
                if (initialRead.length < 2) initialRead.push({symbol, timestamp: now, trade: frame[2], last: frame[1]});
                return {Last: frame[1], Sell: frame[4], Buy: frame[5]};
            },
            GetPosition() {
                return position[symbol] ? [{Type: 0, Price: position[symbol].average,
                    Amount: position[symbol].quantity, Profit: unrealized(symbol)}] : [];
            },
            GetRecords() { candleReads++; throw new Error("No indicators selected by archived trade mode"); },
            Buy(price, amount) { return order(symbol, direction, "Buy", price, amount); },
            Sell(price, amount) { return order(symbol, direction, "Sell", price, amount); }
        };
    }

    class Clock extends Date {
        constructor(...args) { super(...(args.length ? args : [now])); }
        static now() { return now; }
    }
    const exchanges = symbols.map(buildExchange);
    const context = vm.createContext({
        ...parameters, exchange: exchanges[0], exchanges, Date: Clock,
        _C: (func, ...args) => func(...args),
        _N: (value, decimals = 4) => Math.trunc(value * 10 ** decimals) / 10 ** decimals,
        _D: () => new Clock().toISOString(),
        _G: function(key, value) {
            if (arguments.length === 2) {
                globalMemory.set(key, structuredClone(value));
                return;
            }
            return globalMemory.has(key) ? structuredClone(globalMemory.get(key)) : null;
        },
        Log: (...args) => {
            if (args[0] === "\u7cfb\u7edferror" && args[1] !== STOP) fatal = String(args[1].stack || args[1]);
        },
        LogStatus() {},
        LogProfit() {},
        GetCommand() {
            loops++;
            if (control) { ending = true; throw STOP; }
            return null;
        },
        Sleep(ms) {
            if (ending || fatal || now + ms > tapeEnd) throw STOP;
            assert.equal(ms, 1000);
            advance(now + ms);
        }
    }, {codeGeneration: {strings: false, wasm: false}});

    program.runInContext(context, {timeout: 1000});
    try {
        vm.runInContext("main()", context, {timeout: 45000});
    } catch (error) {
        if (error !== STOP) throw error;
    }
    const state = vm.runInContext("({list1,list2,longAddCount,shortAddCount,acc,walletB})", context, {timeout: 250});
    assert.equal(fatal, null, fatal);
    assert.equal(candleReads, 0);
    return {openingCash, wallet, spentFees, paidFunding, realizedGross, markGateMin, maximumNotional,
        maximumPositionAdversity, maxDrawdown, ending: now, equity: valuation(), position, closed, fills, loops,
        state, initialRead, startup, fundingReceipts, orderRejections, accountIo, controls, rate,
        leastBookSizeRatio, highestBookAgeMs, largestTapeGapMs, candleReads,
        transferCredits: globalMemory.get("ToXh") ?? null};
}

const base = simulate();
const lowFee = simulate({rate: 0.0004});
const highFee = simulate({rate: 0.00075});
const rejected = simulate({control: "null orders"});
const numeric = simulate({control: "numeric collateral and null transfer/order", numeric: true, openingCash: 650});
const str = simulate({control: "string collateral threshold", openingCash: 650});

assert(base.loops > 43000);
assert.deepEqual(base.fills.map(f => [f.symbol, f.requestAt, f.fill]), lowFee.fills.map(f => [f.symbol, f.requestAt, f.fill]));
assert.deepEqual(base.fills.map(f => [f.symbol, f.requestAt, f.fill]), highFee.fills.map(f => [f.symbol, f.requestAt, f.fill]));
assert(rejected.controls.length === 2 && rejected.fills.length === 0 && rejected.state.list1[0] > 0 && rejected.state.list1[1] > 0);
assert(numeric.accountIo.some(x => x.verb === "POST" && x.path === "/sapi/v1/futures/transfer"));
assert.equal(numeric.transferCredits, 100);
assert(numeric.controls.length === 2 && numeric.controls.every(order => order.direction === "closebuy"));
assert(symbols.every(symbol => Boolean(numeric.position[symbol])));
assert(!str.accountIo.some(x => x.verb === "POST" && x.path === "/sapi/v1/futures/transfer"));
assert.equal(str.transferCredits, null);
assert.equal(Number.isNaN(Number(str.state.walletB)), true);
assert(base.fills.length >= 2 && !base.accountIo.some(x => x.verb === "POST"));
assert(Math.abs(base.wallet - (base.openingCash + base.realizedGross - base.spentFees - base.paidFunding)) < 1e-10);

const totals = (run, subset = null) => {
    const cohorts = subset ? run.closed.filter(row => row.symbol === subset) : run.closed;
    const sum = key => cohorts.reduce((value, row) => value + row[key], 0);
    return {
        trades: cohorts.length, gross_wins: cohorts.filter(row => row.gross > 0).length,
        fee_wins: cohorts.filter(row => row.afterFees > 0).length, net_wins: cohorts.filter(row => row.net > 0).length,
        win_rate: cohorts.length ? cohorts.filter(row => row.net > 0).length / cohorts.length : null,
        gross: sum("gross"), fees: sum("fees"), after_fees: sum("afterFees"), net: sum("net"), funding: sum("funding")
    };
};
const metrics = totals(base);
const entry = {
    id: 4420, group: "Authored FMZ BTC and ETH perpetual Martingale defaults / compatible scenario",
    period: date + " 00:01:00–23:59:59 UTC",
    market: "Binance USD-M BTCUSDT and ETHUSDT perpetual",
    quote_currency: "USDT", exit: "Authored pullback exits only. Open cohorts at the cut remain excluded from closed-trade P&L.",
    interval: "One authored second per market, alternating within one shared-wallet cycle",
    ...metrics,
    unsettled: symbols.filter(s => base.position[s] !== null).length,
    gross_dd: base.maxDrawdown.gross, fee_dd: base.maxDrawdown.fee, net_dd: base.maxDrawdown.net,
    net_dd_pct: base.maxDrawdown.netPct,
    realized_gross: base.realizedGross, realized_after_fees: base.realizedGross - base.spentFees,
    realized_net: base.wallet - base.openingCash
};

const report = {
    source: pinned,
    primary_references: [
        "https://www.fmz.com/strategy/348791",
        "https://www.fmz.com/syntax-guide/fun/trade/exchange.buy",
        "https://docs.tardis.dev/historical-data-details/binance-futures",
        "https://www.binance.com/en/support/announcement/detail/1d762daf60dd417f9d8a05d44b06a25c",
        "https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9",
        "https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Account-Information-V2",
        "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History"
    ],
    parameters,
    archive_date_selection: "Independent public Tardis monthly sample days in chronological order after the pinned document timestamp 2022-09-14. Each run begins with a fresh account at 00:01 UTC.",
    author_scope: "Public publisher permalink returned 404. The linked robot is explicitly private in the pinned text. Original symbol list, account balances, fee tier, operator commands and fills are not known.",
    assumptions: [
        "Two exchanges[] objects represent one Binance linear USDT-M hedge account with BTCUSDT and ETHUSDT perpetual, initially flat, with USDT 500 simulated cross collateral. No operator commands. Uses unchanged archive JavaScript and offline API objects.",
        "Actual local receipt chronology, latest prints and quotes at each cut, archived mark price for the FMZ Profit field, and latest recorded five-level order-book snapshot on the visible side for zero modeled submission latency. Full market quantities filled from visible depths and independently checked. No actual fills, HTTP writes, accounts or transfers.",
        "Opening 20x margin rate comes from published source. Model rejects insufficient initial margin and asserts a 2%-of-notional maintenance cushion, with maintenance computed using sampled marks. Historical 0.001 quantity grain supported by signed prints and 5-USDT notional limits supported by archived rule announcements.",
        "Fee model is 5 bp per market execution, with 4 bp and 7.5 bp sensitivity (the source status panel uses an indicative 7.5 bp and does not debit simulated fees). Author's account commission rates unknown.",
        "Public Binance funding timestamps and rates applied to open positions. The matching causal archived mark substitutes for blank official rate-history mark prices. Spread and levels are part of gross execution result, so no separate slippage deduction is charged.",
        "Aggregate drawdown is sampled per second on closed and carried marked exposure, figures before and after fees and after funding. Open cohorts stay open at test cutoff. Completed-trade metrics exclude carry.",
        "Current source defaults skip trend signals and all stop options. Short add thresholds reference the long count, and the published Jt setting is unused. These dormant branches do not affect this scenario."
    ],
    market_inputs: manifest,
    baseline: base,
    per_symbol: Object.fromEntries(symbols.map(symbol => [symbol, totals(base, symbol)])),
    fee_sensitivity: [lowFee, highFee].map(run => ({rate: run.rate, ...totals(run), realized_net: run.wallet - run.openingCash,
        end_equity: run.equity.net, max_drawdown: run.maxDrawdown})),
    collateral_and_rejection_controls: {rejected, numeric, str},
    coverage: [[4420, metrics.trades ? "Tested - authored Binance BTC and ETH perpetual grid replay" : "Pending - no natural closures in compatible historical window",
        "Unchanged public source replayed on dated Binance prices, historical books, marks and public funding. Published account state is inaccessible. Only naturally closed simulated cohorts count as trades, and the ending open exposure is reported."]],
    results: metrics.trades ? [entry] : []
};
fs.writeFileSync(process.argv[2] || "fmz-native-round62-4420-binance-perpetual.json", JSON.stringify(report, null, 2) + "\n");
