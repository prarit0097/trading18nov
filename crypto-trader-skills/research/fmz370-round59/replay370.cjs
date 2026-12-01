'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {createHash} = require('node:crypto');
const {gunzipSync, gzipSync} = require('node:zlib');

const FEES = Object.freeze({maker: 0.0002, taker: 0.0005});
const CASH = 100_000;
const TICK = 10; // cents, observed 2022 BTCUSDT price lattice
const VALUE_FACTOR = 100_000; // price cents * integer thousandths BTC -> USDT
const sha = raw => createHash('sha256').update(raw).digest('hex');
class Stop extends Error {}

function replay(input, delay) {
    const {begin, end, trades, book_snapshot_5: books, quotes, derivative_ticker: marks} = input;
    const orders = new Map();
    const positions = new Map();
    const closed = [], journal = [], counts = {}, applied = new Map();
    let cash = CASH, at = begin, direction, nextId = 1, nextPosition = 1;
    let ti = 0, bi = 0, qi = 0, mi = 0, last = null, mark = null, book = null, quote = null;
    let peakGross = CASH, peakNet = CASH, grossDrawdown = 0, netDrawdown = 0;
    let gross = 0, fees = 0, maxCollateral = 0, maxBookAge = 0;
    const count = api => counts[api] = (counts[api] || 0) + 1;

    function snapshot() {
        return [...positions.values()].map(p => ({...p}));
    }

    function nav() {
        const fundingNeutral = [...positions.values()].reduce((sum, p) =>
            sum + (mark[3] * 100 - p.price) * p.side * p.qty / VALUE_FACTOR, 0);
        return [CASH + gross + fundingNeutral, cash + fundingNeutral];
    }

    function track() {
        const [grossNAV, netNAV] = nav();
        peakGross = Math.max(peakGross, grossNAV);
        peakNet = Math.max(peakNet, netNAV);
        grossDrawdown = Math.max(grossDrawdown, peakGross - grossNAV);
        netDrawdown = Math.max(netDrawdown, peakNet - netNAV);
    }

    function collateral() {
        const positionMargin = [...positions.values()].reduce((sum, p) => sum + p.qty * p.price / VALUE_FACTOR, 0);
        const orderMargin = [...orders.values()].reduce((sum, o) =>
            sum + (o.close ? 0 : o.qty * o.limit / VALUE_FACTOR * (1 + FEES.taker)), 0);
        const reserved = positionMargin + orderMargin;
        maxCollateral = Math.max(maxCollateral, reserved);
        return reserved;
    }

    function settle(order, qty, price, kind, proof) {
        assert.ok(qty > 0 && qty <= order.qty && price > 0);
        const heldSide = order.close ? -order.side : order.side;
        let p = positions.get(heldSide);
        const fee = price * qty / VALUE_FACTOR * FEES[kind];
        let realized = 0;
        if (order.close) {
            assert.ok(p && qty <= p.qty);
            realized = (price - p.price) * heldSide * qty / VALUE_FACTOR;
            p.gross += realized;
            p.fees += fee;
            p.qty -= qty;
            p.exited += qty;
            if (!p.qty) {
                closed.push({...p, closed_at: at, net: p.gross - p.fees});
                positions.delete(heldSide);
            }
        } else if (p) {
            p.price = (p.price * p.qty + price * qty) / (p.qty + qty);
            p.qty += qty;
            p.entered += qty;
            p.fees += fee;
        } else {
            p = {id: nextPosition++, side: heldSide, price, qty, entered: qty,
                 exited: 0, gross: 0, fees: fee, opened_at: at};
            positions.set(heldSide, p);
        }
        gross += realized;
        fees += fee;
        cash += realized - fee;
        order.qty -= qty;
        if (!order.qty) orders.delete(order.id);
        journal.push(['fill', at, order.id, order.side, Number(order.close), price, qty,
                      kind, proof, fee, realized, p.id]);
        collateral();
        track();
    }

    function signed(trade) {
        last = trade;
        for (const order of orders.values()) {
            if (trade[1] <= order.posted || Number(order.side === 1) === trade[4]) continue;
            if (order.side === 1 ? trade[5] >= order.limit : trade[5] <= order.limit) continue;
            const qty = Math.min(trade[6], order.qty);
            settle(order, qty, order.limit, 'maker', trade);
            break; // there is at most one outstanding order on the aggressed side
        }
    }

    function advance(until) {
        const stop = Math.min(until, end - 1);
        while (true) {
            // Make tie behavior explicit: consume mark, quote, then trade.
            const marketMark = marks[mi]?.[0] ?? Infinity;
            const marketBook = books[bi]?.[0] ?? Infinity;
            const marketQuote = quotes[qi]?.[0] ?? Infinity;
            const marketTrade = trades[ti]?.[0] ?? Infinity;
            const next = Math.min(marketMark, marketBook, marketQuote, marketTrade);
            if (next > stop) break;
            at = next;
            if (next === marketMark) {
                mark = marks[mi++];
                track();
            } else if (next === marketBook) {
                book = books[bi++];
                applied.clear();
            } else if (next === marketQuote) {
                quote = quotes[qi++];
                applied.clear();
            } else {
                signed(trades[ti++]);
            }
        }
        at = stop;
        assert.ok(last && mark && book && quote);
        if (until >= end) throw new Stop();
    }

    function receive(api) {
        count(api);
        advance(at + delay);
    }

    function submit(side, rawPrice, rawQty) {
        receive(side === 1 ? 'Buy' : 'Sell');
        const close = ['closebuy', 'closesell'].includes(direction);
        assert.equal(side, ['buy', 'closesell'].includes(direction) ? 1 : -1);
        assert.ok(Number.isFinite(rawPrice) && Number.isFinite(rawQty));
        const limit = Math.trunc(rawPrice * 100 + 1e-8);
        const qty = Math.trunc(rawQty * 100 + 1e-8) * 10;
        const held = positions.get(-side);
        const reason = !qty ? 'amount_truncated_to_zero' :
            limit % TICK !== 0 ? 'off_exchange_tick_after_fmz_truncation' :
            close && (!held || qty > held.qty) ? 'reduce_side_amount' :
            !close && collateral() + qty * limit / VALUE_FACTOR * (1 + FEES.taker) > nav()[1] ? 'margin' : null;
        if (reason) {
            journal.push(['reject', at, side, Number(close), rawPrice, rawQty, limit, qty, reason]);
            return null;
        }
        assert.ok(limit > 0 && qty > 0);
        const id = nextId++;
        assert.ok(![...orders.values()].some(o => o.side === side));
        const order = {id, side, close, limit, qty, posted: at};
        const [visible, event, receipt, levels] = book[0] >= quote[0] ? book : quote;
        const cross = side === 1 ? levels[0] <= limit : levels[2] >= limit;
        assert.ok(visible <= at && (!cross || at - event <= 2_000_000),
                  `Causal execution book stale at ${at} (${at - event} us), limit=${limit} top=${levels[0]}/${levels[2]}`);
        maxBookAge = Math.max(maxBookAge, at - event);
        journal.push(['order', at, id, side, Number(close), limit, qty, rawPrice, rawQty, [visible, event, receipt]]);
        orders.set(id, order);
        collateral();
        let eligibleLevels = 0;
        for (let i = side === 1 ? 0 : 2; i < levels.length && order.qty; i += 4) {
            const price = levels[i];
            if (!price || (side === 1 ? price > limit : price < limit)) break;
            eligibleLevels++;
            const key = `${side}:${price}`;
            const used = applied.get(key) ?? 0;
            const fill = Math.min(order.qty, levels[i + 1] - used);
            if (!fill) continue;
            applied.set(key, used + fill);
            settle(order, fill, price, 'taker', [visible, event, receipt, i, used]);
        }
        assert.ok(order.qty === 0 || eligibleLevels < levels.length / 4,
                  `Unobserved deeper liquidity needed at ${at}`);
        return id;
    }

    advance(begin);
    const exchange = Object.freeze({
        GetName() { count('GetName'); return 'Futures_Binance'; },
        SetContractType(type) { count('SetContractType'); assert.equal(type, 'swap'); },
        SetPrecision(price, amount) { count('SetPrecision'); assert.deepEqual([price, amount], [2, 2]); },
        GetTicker() {
            receive('GetTicker');
            journal.push(['ticker', at, last]);
            return {Last: last[5] / 100};
        },
        GetPosition() {
            receive('GetPosition');
            const list = snapshot();
            journal.push(['position', at, list]);
            return list.map(p => ({Type: Number(p.side < 0), Amount: p.qty / 1000, Price: p.price / 100}));
        },
        SetDirection(value) { count('SetDirection'); direction = value; journal.push(['direction', at, value]); },
        Buy(p, q) { return submit(1, p, q); },
        Sell(p, q) { return submit(-1, p, q); },
        GetOrders() {
            receive('GetOrders');
            const result = [...orders.values()];
            journal.push(['poll', at, result.map(o => o.id)]);
            return result.map(o => ({Id: o.id, Amount: o.qty / 1000, Price: o.limit / 100}));
        },
        CancelOrder(id) {
            receive('CancelOrder');
            const cancelled = orders.delete(id);
            journal.push(['cancel', at, id, cancelled]);
            return cancelled;
        },
    });
    const host = vm.createContext({...input.arguments, exchange, PD_LONG: 0, PD_SHORT: 1,
        _C: (fn, ...args) => fn(...args), IsVirtual: () => true,
        Sleep(ms) { assert.ok(ms === 500 || ms === 5000); journal.push(['sleep', at, ms]); advance(at + ms * 1000); },
        Log() {}, _G() { throw new Error('Unexpected persistent state read'); },
    }, {codeGeneration: {strings: false, wasm: false}});
    const options = {timeout: 60_000};
    vm.runInContext(input.source, host, options);
    let termination;
    try {
        vm.runInContext('main();', host, options);
        throw new Error('Unexpected return from source main');
    } catch (error) {
        if (error instanceof Stop) termination = 'historical_data_cutoff';
        else if (error === '\u540c\u65f6\u6709\u591a\u7a7a\u6301\u4ed3') termination = 'authored_dual_position_throw';
        else throw error;
    }
    // Replay ends before a hypothetical post-cutoff onexit cancellation call can fill or settle.
    return {api_delay_us: delay, counts, termination, journal, closed, terminal: {
        at, gross, fees, cash, net: gross - fees, marked_gross: nav()[0] - CASH, marked_net: nav()[1] - CASH,
        marked_gross_drawdown: grossDrawdown, marked_net_drawdown: netDrawdown,
        open: snapshot(), resting: [...orders.values()], last_mark: mark, maxCollateral, maxBookAge,
    }};
}

try {
    const raw = fs.readFileSync('./stage370.json.gz');
    const input = JSON.parse(gunzipSync(raw));
    assert.equal(sha(input.source), input.provenance.source.body_sha256);
    const results = [200_000, 100_000, 500_000].map(delay => replay(input, delay));
    const output = {input_sha256: sha(raw), worker_sha256: sha(fs.readFileSync(__filename)),
        scope: [input.begin, input.end], provenance: input.provenance, arguments: input.arguments,
        fee_rates: FEES, starting_cash: CASH, results};
    fs.writeFileSync(process.argv[2] || './receipt370.json.gz', gzipSync(JSON.stringify(output)));
} catch (error) {
    fs.writeFileSync('./runtime370.txt', String(error.stack || error));
    process.exitCode = 1;
}
