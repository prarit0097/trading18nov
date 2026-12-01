const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { gunzipSync } = require('node:zlib');

const read = file => fs.readFileSync(path.join(__dirname, file));
const sha = value => createHash('sha256').update(value).digest('hex');
const ONE = 100_000_000;
const USD = BigInt(ONE) ** 2n;
const FEE_DIVISOR = 1000n;
const START_CASH = 50_000n * USD;
const MIN_NOTIONAL = 10n * USD;
const BASE_STEP = 1000;
const PRICE_STEP = 1_000_000;

assert.match(process.argv[2], /^spot-grid-(first|repeat)\.json$/);
process.on('uncaughtException', error => {
  fs.writeFileSync(path.join(__dirname, `${process.argv[2]}.error.txt`), String(error.stack || error));
  process.exitCode = 1;
});
const rawJob = read('spot-grid-job.json');
const job = JSON.parse(rawJob);
const { file, sha256, end_us: end } = job.market;
const tape = read(file);
assert.equal(sha(tape), sha256);
const [boards, prints] = JSON.parse(gunzipSync(tape));
const books = new Map(boards.map(board => [board[0], board]));

function run(config) {
  assert.equal(sha(config.source), config.source_sha256);
  const ended = Symbol('end of historical window');
  const orders = [], fills = [], actions = [], marks = [];
  const open = new Map(), depletions = new Map(), seen = new Set();
  let now = boards[0][0], pidx = 0, cash = START_CASH, stock = ONE;
  let frozenCash = 0n, frozenStock = 0, tickerCalls = 0, sourceLogs = 0;
  const value = (p, q) => BigInt(p) * BigInt(q);
  const buyCost = (p, q) => value(p, q) + value(p, q) / FEE_DIVISOR;

  function fill(order, p, q, time, type, witness) {
    assert.ok(q > 0 && q <= order.left);
    const gross = value(p, q), fee = gross / FEE_DIVISOR;
    if (type === 'resting') {
      if (order.side === 1) frozenCash -= buyCost(order.p, order.left) - buyCost(order.p, order.left - q);
      else frozenStock -= q;
    }
    order.left -= q;
    if (!order.left) open.delete(order.id);
    cash -= BigInt(order.side) * gross + fee;
    stock += order.side * q;
    assert.ok(cash >= frozenCash && stock >= frozenStock && frozenCash >= 0 && frozenStock >= 0);
    fills.push({ order: order.id, p, q, time, type, witness });
  }

  function advance(cut) {
    while (pidx < prints.length && prints[pidx][0] <= cut) {
      const [time, exchange, tradeId, side, p, q] = prints[pidx++];
      if (seen.has(tradeId)) continue;
      seen.add(tradeId);
      const candidates = [...open.values()].filter(order =>
        order.side === -side && time > order.time && (p - order.p) * order.side < 0);
      candidates.sort((a, b) => a.side * (b.p - a.p) || a.id - b.id);
      let left = q;
      for (const order of candidates) {
        if (!left) break;
        const take = Math.min(left, order.left);
        fill(order, order.p, take, time, 'resting', [tradeId, exchange, p, q]);
        left -= take;
      }
    }
  }

  function submit(side, price, quantity) {
    const board = books.get(now);
    assert.ok(board && board[1] <= now);
    const p = Math.round(price * ONE / PRICE_STEP) * PRICE_STEP;
    assert.ok(Math.abs(p / ONE - price) < 1e-7);
    const q = Math.floor((quantity * ONE + 1e-6) / BASE_STEP) * BASE_STEP;
    const order = { id: orders.length + 1, side, p, q, left: q, time: now, limitRequested: price, quantityRequested: quantity };
    orders.push(order);
    actions.push(['send', now, order.id]);
    if (p <= 0 || q <= 0 || value(p, q) < MIN_NOTIONAL) order.reject = 'minimum';
    else if ((side === 1 && buyCost(p, q) > cash - frozenCash) || (side === -1 && q > stock - frozenStock)) order.reject = 'balance';
    else if ([...open.values()].some(o => o.side === -side && (p - o.p) * side >= 0)) order.reject = 'self-cross';
    if (order.reject) return null;
    const ladder = board[side === 1 ? 3 : 2];
    for (const [level, amount, revision] of ladder) {
      if (!order.left || (level - p) * side > 0) break;
      const key = `${side}/${level}/${revision}`;
      const allocated = depletions.get(key) || 0;
      assert.ok(allocated <= amount);
      const take = Math.min(order.left, amount - allocated);
      if (!take) continue;
      fill(order, level, take, now, 'crossing', [board[1], revision, amount]);
      depletions.set(key, allocated + take);
    }
    if (order.left) {
      assert.ok(ladder.length < 20 || (ladder.at(-1)[0] - p) * side > 0);
      if (side === 1) frozenCash += buyCost(p, order.left);
      else frozenStock += order.left;
      open.set(order.id, order);
    }
    return order.id;
  }

  const exchange = {
    GetAccount: () => ({ Balance: Number(cash - frozenCash) / Number(USD), FrozenBalance: Number(frozenCash) / Number(USD),
      Stocks: (stock - frozenStock) / ONE, FrozenStocks: frozenStock / ONE }),
    GetTicker() {
      tickerCalls += 1;
      const board = books.get(now);
      return board ? { Buy: board[2][0][0] / ONE, Sell: board[3][0][0] / ONE } : null;
    },
    GetOrders: () => [...open.values()].map(o => ({ Id: o.id, Price: o.p / ONE, Type: o.side === 1 ? 0 : 1 })),
    CancelOrder(id) {
      const order = open.get(id);
      actions.push(['cancel', now, id, order?.left ?? 0]);
      if (!order) return false;
      if (order.side === 1) frozenCash -= buyCost(order.p, order.left);
      else frozenStock -= order.left;
      return open.delete(id);
    },
    Buy: (p, q) => submit(1, p, q),
    Sell: (p, q) => submit(-1, p, q),
    SetRate: rate => assert.equal(rate, 1),
  };
  const mark = () => {
    const board = books.get(now);
    if (board) marks.push([now, board[2][0][0], cash, stock]);
  };
  function sleep(ms) {
    assert.ok(Number.isInteger(ms) && ms >= 1000 && ms <= 60000);
    mark();
    now += ms * 1000;
    advance(Math.min(now, end - 1));
    if (now >= end) throw ended;
  }
  const scope = { ...config.params, exchange, ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1,
    Log() {}, LogStatus() {}, SetErrorFilter() {}, EnableLog() {}, LogProfit() { sourceLogs += 1; },
    _N: (x, n = 4) => Math.trunc(x * (10 ** n) + 1e-10) / (10 ** n),
    _C(fn) {
      for (let i = 0; i < 20; i++) {
        const item = fn();
        if (item !== null) return item;
        sleep(config.params.Interval);
      }
      throw Error('No causal observation');
    },
    Sleep: sleep,
  };
  advance(now);
  try {
    vm.runInNewContext(`${config.source}\nmain()`, scope, { timeout: 120000, contextCodeGeneration: { strings: false, wasm: false } });
    assert.fail('Strategy terminated before the historical boundary');
  } catch (error) { if (error !== ended) throw error; }
  marks.push([end - 1, boards.at(-1)[2][0][0], cash, stock]);
  return { start: boards[0][0], end, tickerCalls, sourceLogs, orders, fills, actions, marks, cash, stock, frozenCash,
    frozenStock, terminalIds: [...open.keys()] };
}

const outputs = {};
for (const [id, config] of Object.entries(job.source)) outputs[id] = run(config);
const receipt = { job_sha256: sha(rawJob), worker_sha256: sha(read(path.basename(__filename))), outputs };
fs.writeFileSync(path.join(__dirname, process.argv[2]), JSON.stringify(receipt, (_, value) => typeof value === 'bigint' ? value.toString() : value) + '\n');
