"use strict";

const { createHash } = require("node:crypto");
const fs = require("node:fs");
const vm = require("node:vm");
const { gunzipSync } = require("node:zlib");
const assert = require("node:assert/strict");

const [inputFile, outputFile] = process.argv.slice(2);
const input = fs.readFileSync(inputFile);
const archive = JSON.parse(gunzipSync(input));
const sha = data => createHash("sha256").update(data).digest("hex");
const FACE = 100, FEE = 0.0005, SEED_BTC = 0.1;
const DELAY = 25_000, BOOK_AGE = 250_000;
const seeds = [20210401, 4680, 5463, 13, 29, 47, 101, 107];

function simulate(program, seed, maxAge) {
  const book = program.quotes;
  let now = archive.start, cursor = 0, randomState = seed;
  let status = "finished", rejected = null, markTop = SEED_BTC * 2, markDD = 0;
  const orders = [], draws = [], closed = [], poll = [0, 0, 0];
  const endSignal = {};
  const rejection = {};
  const used = new Map();
  const full = () => ({ cash: SEED_BTC, positions: { long: [], short: [] }, direction: null });
  const accounts = [full(), full(), full()];
  const amount = (account, type) => account.positions[type].reduce((sum, lot) => sum + lot.qty, 0);

  function mark(quote) {
    const price = (quote[3] + quote[5]) / 2;
    const equity = accounts.map(account => {
      const unrealized = Object.entries(account.positions).reduce((sum, [type, lots]) =>
        sum + lots.reduce((sub, lot) => sub + (type === "long" ? 1 : -1) *
          lot.qty * FACE * (1 / lot.price - 1 / price), 0), 0);
      const balance = account.cash + unrealized;
      const margin = (amount(account, "long") + amount(account, "short")) * FACE / price;
      assert(balance > margin, "modeled full collateral exceeded");
      return balance;
    });
    const value = equity[1] + equity[2];
    markTop = Math.max(markTop, value);
    markDD = Math.max(markDD, markTop - value);
    return equity;
  }

  function advance(target) {
    now = Math.min(archive.end, target);
    while (cursor + 1 < book.length && book[cursor + 1][0] <= now) {
      cursor += 1;
      mark(book[cursor]);
    }
    if (target >= archive.end) throw endSignal;
  }

  function conflicts(quote, buy, price) {
    const prints = program.prints;
    let lo = 0, hi = prints.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (prints[mid][0] < quote[1]) lo = mid + 1;
      else hi = mid;
    }
    for (let j = lo; j < prints.length && prints[j][0] <= now; j++) {
      const [, takerBuy, trade] = prints[j];
      if (takerBuy === buy && (buy ? trade >= price : trade <= price)) return true;
    }
    return false;
  }

  function submit(index, command, limit, qty) {
    const account = accounts[index];
    const side = account.direction;
    const buy = side === "buy" || side === "closesell";
    const opening = side === "buy" || side === "sell";
    const long = side === "buy" || side === "closebuy";
    const type = long ? "long" : "short";
    assert(limit === -1 && buy === (command === "Buy") && qty > 0 && Number.isInteger(qty));
    const submitted = now;
    advance(now + DELAY);
    const q = book[cursor];
    const price = q[buy ? 5 : 3], rawCapacity = q[buy ? 6 : 4];
    const key = cursor + ":" + buy;
    const taken = used.get(key) || 0;
    const out = { index, direction: side, qty, submitted, at: now, quote: q, price, taken };
    const age = Math.max(now - q[1], now - q[2]);
    if (q[0] > now || age > maxAge || taken + qty > rawCapacity ||
        (age > BOOK_AGE && conflicts(q, buy, price))) {
      rejected = out;
      throw rejection;
    }
    const fee = qty * FACE / price * FEE;
    out.fee = fee;
    used.set(key, taken + qty);
    orders.push(out);
    account.cash -= fee;
    if (opening) {
      account.positions[type].push({ qty, price, fee });
    } else {
      let remaining = qty, gross = 0, entryFee = 0;
      const lots = account.positions[type];
      while (remaining) {
        const lot = lots[0];
        const n = Math.min(remaining, lot.qty);
        const allocated = lot.fee * n / lot.qty;
        gross += (long ? 1 : -1) * n * FACE * (1 / lot.price - 1 / price);
        entryFee += allocated;
        lot.fee -= allocated;
        lot.qty -= n;
        remaining -= n;
        if (lot.qty === 0) lots.shift();
      }
      account.cash += gross;
      closed.push({ index, at: now, qty, gross, fees: fee + entryFee, net: gross - fee - entryFee });
    }
    mark(q);
    return orders.length;
  }

  const host = accounts.map((account, index) => ({
    GetName: () => "Futures_OKCoin",
    GetLabel: () => "paper " + index,
    SetContractType: kind => assert.equal(kind, program.defaults.refCt),
    SetPrecision: (price, qty) => {
      assert.equal(price, program.defaults.pricePrecision);
      assert.equal(qty, program.defaults.amountPrecision);
    },
    SetDirection: dir => { account.direction = dir; },
    GetAccount: () => ({ Balance: account.cash, Stocks: 0 }),
    GetPosition: () => {
      poll[index] += 1;
      return ["long", "short"].map((type, Type) =>
        ({ Type, Amount: amount(account, type), ContractType: program.defaults.refCt }));
    },
    Buy: (limit, qty) => submit(index, "Buy", limit, qty),
    Sell: (limit, qty) => submit(index, "Sell", limit, qty),
  }));
  const clock = class extends Date {
    constructor(...args) { super(...(args.length ? args : [Math.floor(now / 1000)])); }
  };
  const random = Object.create(Math);
  random.random = () => {
    randomState = (1664525 * randomState + 1013904223) >>> 0;
    const result = randomState / 4294967296;
    draws.push([now, result]);
    return result;
  };
  const sandbox = {
    ...program.defaults,
    exchange: host[0], exchanges: host, PD_LONG: 0, PD_SHORT: 1,
    Math: random, Date: clock, _: { each: (xs, fn) => xs.forEach(fn) },
    _C: fn => fn(), _D: () => "", _N: (x, digits) => Math.trunc(x * 10 ** digits) / 10 ** digits,
    IsVirtual: () => true, Sleep: ms => advance(now + ms * 1000),
    Log() {}, LogReset() {}, LogStatus() {},
  };
  assert.equal(sha(program.code), program.source.source_sha256);
  try {
    advance(archive.start);
    vm.runInNewContext(program.code + "\nmain();", sandbox, { timeout: 4000 });
    throw new Error("Original program unexpectedly returned");
  } catch (error) {
    if (error === rejection) status = "unverified order depth";
    else if (error?.name === "ReferenceError" && /followRatio/.test(error.message)) {
      status = error.name + ": " + error.message;
    } else if (error !== endSignal) throw error;
  }
  return {
    seed, maxAge, status, now, draws, poll, orders, closed, rejected,
    positions: accounts.map(a => [amount(a, "long"), amount(a, "short")]),
    cash: accounts.map(a => a.cash),
    marked: mark(book[cursor]), markedFollowerDrawdown: markDD,
  };
}

const cases = Object.fromEntries(Object.entries(archive.programs).map(([id, program]) =>
  [id, (id === "4680" ? [BOOK_AGE, 500_000] : [BOOK_AGE]).flatMap(age =>
    seeds.map(seed => simulate(program, seed, age)))]));
fs.writeFileSync(outputFile, JSON.stringify({
  input_sha256: sha(input), settings: { FACE, FEE, SEED_BTC, DELAY, BOOK_AGE }, cases,
}) + "\n");
for (const [id, runs] of Object.entries(cases)) {
  console.log(id, runs.map(r => [r.seed, r.maxAge, r.status, r.orders.length, r.closed.length]));
}
