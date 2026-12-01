"use strict";
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const vm = require("node:vm");
const { gunzipSync } = require("node:zlib");
const assert = require("node:assert/strict");

const [input, output] = process.argv.slice(2);
const raw = fs.readFileSync(input);
const data = JSON.parse(gunzipSync(raw));
const digest = value => createHash("sha256").update(value).digest("hex");
assert.equal(digest(data.source), data.source_evidence.body_sha256);
const SCALE = data.scale, INITIAL = 5000, STRICT_AGE = 5_000_000;
const MAKER = .0002, TAKER = .0004;
const coins = Object.keys(data.markets);
const profiles = [[25_000, 25_000, STRICT_AGE], [25_000, 25_000, 60_000_000], [50_000, 50_000, 60_000_000]];

function tickNumber(n, digits) { return Math.trunc(n * 10 ** digits) / 10 ** digits; }
function binaryEnd(tape, timestamp, field) {
  let lo = 0, hi = tape.length;
  while (lo < hi) {
    const at = (hi + lo) >> 1;
    if (tape[at][field] <= timestamp) lo = at + 1;
    else hi = at;
  }
  return lo;
}
function asOf(tape, t) { return tape[binaryEnd(tape, t, 0) - 1]; }

function replay(placeDelay, cancelDelay, ageLimit) {
  let now = data.start, cash = INITIAL, selected, direction, counter = 0;
  let maxQuoteAge = 0, stopped = "complete", latest = {}, markedPeak = INITIAL, markedDrawdown = 0;
  const boundary = Symbol("end"), unreliable = Symbol("missing quote");
  const states = Object.fromEntries(coins.map(c => [c, { position: 0, average: 0, openingFee: 0 }]));
  const orders = [], fills = [], closed = [], captures = [], ledger = new Map();
  const stats = { polls: 0, canceled: 0, limitDrift: 0, makerThrough: 0,
                  unverifiedAmount: 0, carriedQuotes: 0 };
  let pending = null, missingQuote = null;
  const abs = Math.abs;
  const quoteAt = (coin, time) => {
    const quote = asOf(data.markets[coin].quotes, time);
    const age = quote ? Math.max(time - quote[1], time - quote[2]) : Infinity;
    if (!quote || age > ageLimit) {
      missingQuote = [coin, time, quote || null];
      throw unreliable;
    }
    if (age > STRICT_AGE) {
      const prints = data.markets[coin].trades;
      const lower = binaryEnd(prints, quote[1] - 1, 0);
      const upper = binaryEnd(prints, time, 0);
      let usedBid = 0, usedAsk = 0;
      for (let i = lower; i < upper; i++) {
        const [, , buyerMaker, price, size] = prints[i];
        if (price <= quote[3] && buyerMaker) usedBid += size;
        if (price >= quote[5] && !buyerMaker) usedAsk += size;
        if (price < quote[3] || price > quote[5] ||
            usedBid >= quote[4] || usedAsk >= quote[6]) {
          missingQuote = [coin, time, quote, prints[i]];
          throw unreliable;
        }
      }
      stats.carriedQuotes++;
    }
    maxQuoteAge = Math.max(maxQuoteAge, time - quote[1], time - quote[2]);
    return quote;
  };
  const exchangeInfo = JSON.stringify({ symbols: coins.map(coin => {
    const { price_grid, size_grid, minimum_order_model } = data.markets[coin];
    return {
      symbol: coin + "USDT", baseAsset: coin,
      filters: [{ tickSize: price_grid / SCALE }, { stepSize: size_grid / SCALE, minQty: minimum_order_model / SCALE }],
    };
  }) });
  const valueAt = (state, mid) => state.position / SCALE * (mid - state.average);
  const view = () => {
    const items = coins.map(coin => {
      const q = asOf(data.markets[coin].quotes, now);
      const mid = (q[3] + q[5]) / (2 * SCALE);
      const p = states[coin];
      const positionAmt = p.position / SCALE;
      return { symbol: coin + "USDT", initialMargin: abs(positionAmt) * mid, maintMargin: abs(positionAmt) * mid * .01,
               unRealizedProfit: valueAt(p, mid), unrealizedProfit: valueAt(p, mid), entryPrice: p.average, positionAmt };
    }).filter(x => x.positionAmt);
    const nav = items.reduce((s, item) => s + item.unRealizedProfit, cash);
    assert(nav > items.reduce((s, item) => s + item.initialMargin + item.maintMargin, 0));
    markedPeak = Math.max(markedPeak, nav);
    markedDrawdown = Math.max(markedDrawdown, markedPeak - nav);
    return { items, nav };
  };
  function tradeAt(coin, side, order, qty, rawPrice, style, witness, at) {
    now = at;
    const price = rawPrice / SCALE, state = states[coin];
    const sign = side === "buy" ? 1 : -1;
    const old = state.position;
    const reduce = old * sign < 0 ? Math.min(abs(old), qty) : 0;
    const open = qty - reduce;
    const rate = style === "maker" ? MAKER : TAKER;
    const fee = price * qty / SCALE * rate;
    fills.push({ order, coin, side, qty, rawPrice, style, witness, at, fee });
    cash -= fee;
    if (reduce) {
      const entryFee = state.openingFee * reduce / abs(old);
      const gross = (price - state.average) * reduce / SCALE * Math.sign(old);
      const fees = entryFee + price * reduce / SCALE * rate;
      closed.push({ order, coin, qty: reduce, at, gross, fees, net: gross - fees });
      state.openingFee -= entryFee;
      cash += gross;
    }
    state.position = old + sign * reduce;
    if (open) {
      state.average = (abs(state.position) * state.average + open * price) / (abs(state.position) + open);
      state.position += sign * open;
      state.openingFee += price * open / SCALE * rate;
    }
    if (state.position === 0) {
      state.average = 0;
      state.openingFee = 0;
    }
    view();
  }
  function submit(coin, side, price, amount) {
    assert.equal(selected, coin);
    assert.equal(direction, side);
    assert(!pending);
    const buy = side === "buy";
    const limit = Math.round(price * SCALE), qty = Math.round(amount * SCALE);
    const step = data.markets[coin].size_grid;
    assert.equal(limit, latest[coin][buy ? 5 : 3]);
    assert(qty > step && qty % step === 0);
    const event = { id: ++counter, coin, side, seen: now, arrives: now + placeDelay,
                    cancels: now + placeDelay + cancelDelay, limit, qty, signal_quote: latest[coin] };
    if (event.cancels >= data.end) throw boundary;
    orders.push(event);
    const live = quoteAt(coin, event.arrives);
    if (Math.max(event.arrives - live[1], event.arrives - live[2]) > STRICT_AGE) {
      orders.pop();
      missingQuote = [coin, event.arrives, live, "execution needs fresh displayed size"];
      throw unreliable;
    }
    const top = live[buy ? 5 : 3], size = live[buy ? 6 : 4];
    const aggressive = buy ? top <= limit : top >= limit;
    pending = { event, remaining: qty, showsCross: aggressive };
    if (aggressive) {
      const n = Math.min(qty, size);
      tradeAt(coin, side, event.id, n, top, "taker", live, event.arrives);
      pending.remaining -= n;
    } else {
      stats.limitDrift += 1;
    }
    return event.id;
  }
  function cancel(id) {
    assert(pending && pending.event.id === id);
    const { event } = pending;
    const { coin, side, limit, arrives, cancels } = event;
    const wantsBuy = side === "buy";
    const tape = data.markets[coin].trades;
    let cursor = binaryEnd(tape, arrives, 0);
    // A print at the limit has unknown queue position. Require a later print beyond it.
    while (pending.remaining && cursor < tape.length && tape[cursor][0] < cancels) {
      const trade = tape[cursor++];
      const [when, , makerIsBuy, p, q] = trade;
      if (makerIsBuy === Number(wantsBuy) && (wantsBuy ? p < limit : p > limit)) {
        const n = Math.min(q, pending.remaining);
        tradeAt(coin, side, id, n, limit, "maker", trade, when);
        stats.makerThrough += 1;
        pending.remaining -= n;
      }
    }
    event.remainder_canceled = pending.remaining;
    stats.canceled += Number(pending.remaining > 0);
    now = cancels;
    pending = null;
  }
  const clock = class extends Date { static now() { return Math.floor(now / 1000); } };
  const exchange = {
    GetAccount() {
      const a = view();
      return { Info: {
        positions: a.items, totalInitialMargin: a.items.reduce((s, p) => s + p.initialMargin, 0),
        totalMaintMargin: a.items.reduce((s, p) => s + p.maintMargin, 0),
        totalMarginBalance: a.nav, totalWalletBalance: cash, totalUnrealizedProfit: a.nav - cash,
      } };
    },
    GetPosition() { return view().items; },
    GetRawJSON() { return JSON.stringify(view().items); },
    IO(key, value) {
      assert.equal(key, "currency");
      selected = value.split("_")[0];
      assert(coins.includes(selected));
    },
    SetContractType(type) { assert.equal(type, "swap"); },
    SetDirection(s) { direction = s; },
    Buy(p, q, c) { return submit(c, "buy", p, q); },
    Sell(p, q, c) { return submit(c, "sell", p, q); },
    CancelOrder: cancel,
  };
  const env = {
    ...data.params,
    Trade_symbols: coins.join(","), exchange, Date: clock, _N: tickNumber,
    _G(key, ...values) {
      if (values.length) ledger.set(key, structuredClone(values[0]));
      return structuredClone(ledger.get(key));
    },
    HttpQuery(url) {
      if (url.endsWith("/exchangeInfo")) return exchangeInfo;
      assert(url.endsWith("/ticker/bookTicker"));
      stats.polls++;
      latest = Object.fromEntries(coins.map(coin => [coin, quoteAt(coin, now)]));
      return JSON.stringify(coins.map(coin => ({
        symbol: coin + "USDT", bidPrice: latest[coin][3] / SCALE, askPrice: latest[coin][5] / SCALE,
      })));
    },
    Log(...items) {
      if (String(items[1]).includes("达不到最小成交")) stats.unverifiedAmount++;
    },
    LogStatus(line) {
      const text = String(line);
      const i = text.indexOf(" Index:");
      const j = text.indexOf("\n", i);
      assert(i > 0 && j > i);
      captures.push([now, Number(text.slice(i + 7, j))]);
    },
    _D: () => "", LogProfit() {},
    Sleep(ms) {
      assert.equal(ms, 5000);
      if (now + ms * 1000 >= data.end) {
        now = data.end;
        throw boundary;
      }
      now += ms * 1000;
    },
  };
  const initialSource = data.source + "\nmain()";
  try {
    vm.compileFunction(initialSource, [], {
      parsingContext: vm.createContext(env, { codeGeneration: { strings: false, wasm: false } }),
    })();
  } catch (err) {
    if (err === unreliable) stopped = "quote coverage incomplete";
    else if (err !== boundary) throw err;
  }
  const end = view();
  return { placeDelay, cancelDelay, ageLimit, now, stopped, missingQuote, stats, orders, fills, closed, captures,
           maxQuoteAge, cash, states, marked: end.nav, markedDrawdown };
}
const out = { input_sha256: digest(raw), initial_cash: INITIAL,
              model: { maker: MAKER, taker: TAKER, strict_age_us: STRICT_AGE }, runs: profiles.map(p => replay(...p)) };
fs.writeFileSync(output, JSON.stringify(out) + "\n");
for (const x of out.runs) console.log(x.placeDelay, x.ageLimit, x.stopped, x.orders.length, x.fills.length,
  Object.fromEntries(coins.map(c => [c, x.closed.filter(z => z.coin === c).length])), x.missingQuote);
