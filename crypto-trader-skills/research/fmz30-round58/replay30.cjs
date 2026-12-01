const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

assert.ok(/^replay-(first|repeat)\.json$/.test(process.argv[2]));
process.on('uncaughtException', (error) => {
  fs.writeFileSync(path.join(__dirname, process.argv[2] + '.error.txt'), String(error.stack || error));
  process.exitCode = 1;
});
const { gunzipSync } = require('node:zlib');

const read = (p) => fs.readFileSync(path.join(__dirname, p));
const sha = (v) => createHash('sha256').update(v).digest('hex');
const job = JSON.parse(read('job30.json'));
assert.equal(sha(job.source), job.javascript_sha256);
function sourceTape(meta) {
  const bytes = read(meta.file);
  assert.equal(sha(bytes), meta.sha256);
  return JSON.parse(gunzipSync(bytes));
}

const [quotes, books, tapes] = [job.quote_polls, job.books, job.signed_prints].map(sourceTape);
const [start, end, step] = [job.assigned_start_us, job.assigned_end_exclusive_us, job.step_us];
assert.equal(quotes[0].length, (end - start) / step);
assert.equal(quotes[0].length, quotes[1].length);
const candidate = new Map(job.qualified_polls.map(([tick, direction, limit]) => [tick, [direction, limit]]));
const ONE = 100000000, CASH_SCALE = BigInt(ONE) ** 2n;
const terminal = Symbol('historical sample ended');
const initialCash = BigInt(job.starting_quote_usdt_per_venue) * CASH_SCALE;
const wallets = job.venues.map(() => ({ cash: initialCash, coins: job.starting_coin_atoms_per_venue, cashHeld: 0n, coinsHeld: 0 }));
const printIndex = [0, 0], seenPrints = [new Set(), new Set()], pending = [new Map(), new Map()];
const orders = [], fills = [], rejections = [], sourceProfitRecords = [], partialLevels = new Map();
const counters = { scans: 0, tickerRequests: [0, 0], accountReads: [0, 0], matchedTradeMessages: [0, 0], duplicateTradeIds: [0, 0] };
let tick = 0;
const now = () => start + tick * step;
const notional = (p, q) => BigInt(p) * BigInt(q);
const fee = (slot, value) => value * BigInt(job.fee_bps_per_venue[slot]) / 10000n;
const cost = (slot, p, q) => { const value = notional(p, q); return value + fee(slot, value); };

function settle(order, p, q, role, time, witness) {
  assert.ok(q > 0 && q <= order.left && time >= order.time);
  const wallet = wallets[order.slot];
  const value = notional(p, q), charge = fee(order.slot, value);
  const previousLeft = order.left;
  order.left -= q;
  if (order.resting) {
    if (order.side === 1) wallet.cashHeld -= cost(order.slot, order.limit, previousLeft) - cost(order.slot, order.limit, order.left);
    else wallet.coinsHeld -= q;
    if (!order.left) pending[order.slot].delete(order.id);
  }
  wallet.cash -= BigInt(order.side) * value + charge;
  wallet.coins += order.side * q;
  assert.ok(wallet.cash >= wallet.cashHeld && wallet.coins >= wallet.coinsHeld);
  assert.ok(wallet.cashHeld >= 0n && wallet.coinsHeld >= 0);
  fills.push({ id: order.id, slot: order.slot, time, p, q, role, value, charge, witness });
}

function advance(cut) {
  while (true) {
    const first = tapes[0][printIndex[0]];
    const second = tapes[1][printIndex[1]];
    const possible = !second || (first && first[0] <= second[0]) ? 0 : 1;
    const print = possible === 0 ? first : second;
    if (!print || print[0] > cut) return;
    printIndex[possible] += 1;
    const [local, exchange, tradeId, side, p, amount] = print;
    if (seenPrints[possible].has(tradeId)) { counters.duplicateTradeIds[possible] += 1; continue; }
    seenPrints[possible].add(tradeId);
    if (!pending[possible].size) continue;
    let left = amount;
    const eligible = [...pending[possible].values()].filter((o) => o.side === -side && o.time < local && (p - o.limit) * o.side < 0);
    eligible.sort((x, y) => x.side * (y.limit - x.limit) || x.id - y.id);
    for (const order of eligible) {
      if (!left) break;
      const consumed = Math.min(order.left, left);
      settle(order, order.limit, consumed, 'resting-through', local, [tradeId, exchange, p, amount]);
      left -= consumed;
    }
    if (left < amount) counters.matchedTradeMessages[possible] += 1;
  }
}

function submit(slot, side, price, quantity) {
  assert.ok(candidate.has(tick), `Authored signal disagrees with staged quotes at tick ${tick}`);
  const [direction, limit] = candidate.get(tick);
  assert.equal(slot, side === -1 ? direction : 1 - direction);
  assert.ok(price >= limit / ONE - 1e-9 && price < limit / ONE + 0.010000001);
  const q = Math.round(quantity * ONE);
  assert.equal(q, 2000000);
  const order = { id: orders.length + 1, slot, side, limit, q, left: q, tick, time: now(), accepted: true, resting: false };
  orders.push(order);
  const wallet = wallets[slot];
  if ((side === 1 && wallet.cash - wallet.cashHeld < cost(slot, limit, q)) || (side === -1 && wallet.coins - wallet.coinsHeld < q)) {
    order.accepted = false;
    rejections.push({ id: order.id, reason: 'insufficient unreserved inventory at submission' });
    return null;
  }
  if (books[slot][String(tick)]) {
    const [revision, _, bookSide, levels] = books[slot][String(tick)];
    assert.equal(bookSide, side === -1 ? 'bid' : 'ask');
    assert.ok(revision <= order.time);
    for (const [p, visible, levelRevision] of levels) {
      assert.ok((p - limit) * side <= 0 && levelRevision <= revision);
      const key = `${slot}/${side}/${p}/${levelRevision}`;
      const used = partialLevels.get(key) || 0;
      assert.ok(visible >= used);
      const take = Math.min(order.left, visible - used);
      if (take) {
        settle(order, p, take, 'crossing-l2', order.time, [revision, levelRevision, p, visible]);
        partialLevels.set(key, used + take);
      }
      if (!order.left) break;
    }
  }
  if (order.left) {
    order.resting = true;
    if (side === -1) wallet.coinsHeld += order.left;
    else wallet.cashHeld += cost(slot, limit, order.left);
    pending[slot].set(order.id, order);
  }
  return order.id;
}

const scope = {
  ...job.params, _D: () => now(), _C: (fn) => fn(), LogStatus() {},
  LogProfit(value, quote) { sourceProfitRecords.push([now(), value, quote]); },
  Sleep(ms) {
    assert.equal(ms, 300);
    counters.scans += 1;
    tick += 1;
    if (now() === end) { advance(end - 1); throw terminal; }
    advance(now());
  },
  exchanges: job.venues.map((name, slot) => ({
    GetName: () => name === 'binance' ? 'Binance' : 'Huobi',
    SetPrecision(amount, price) { assert.equal(amount, 2); assert.equal(price, 2); },
    GetAccount() {
      counters.accountReads[slot] += 1;
      const wallet = wallets[slot];
      return { Balance: Number(wallet.cash - wallet.cashHeld) / Number(CASH_SCALE), Stocks: (wallet.coins - wallet.coinsHeld) / ONE,
        FrozenBalance: Number(wallet.cashHeld) / Number(CASH_SCALE), FrozenStocks: wallet.coinsHeld / ONE };
    },
    Go(key) {
      assert.equal(key, 'GetTicker');
      counters.tickerRequests[slot] += 1;
      const live = quotes[slot][tick];
      if (live) assert.ok(live[0] <= now());
      return { wait: () => live ? { Buy: live[2] / ONE, Sell: live[3] / ONE } : null };
    },
    Sell: (price, amount) => submit(slot, -1, price, amount),
    Buy: (price, amount) => submit(slot, 1, price, amount),
  })),
};

advance(now());
try {
  vm.runInNewContext(job.source + '\nmain()', scope, { filename: 'pinned-fmz30.js', timeout: 180000,
    contextCodeGeneration: { strings: false, wasm: false } });
  assert.fail('Expected only the historical-boundary exit');
} catch (error) { if (error !== terminal) throw error; }

assert.equal(counters.scans, quotes[0].length);
assert.deepEqual(counters.tickerRequests, [counters.scans, counters.scans]);
assert.equal(orders.length % 2, 0);
for (let i = 0; i < orders.length; i += 2) {
  assert.equal(orders[i].tick, orders[i + 1].tick);
  assert.equal(orders[i].side, -1);
  assert.equal(orders[i + 1].side, 1);
}
const receipt = { worker_sha256: sha(read(path.basename(__filename))), source_sha256: job.javascript_sha256,
  job_sha256: sha(read('job30.json')), counters, orders, fills, rejections, wallets,
  open_ids: pending.map((p) => [...p.keys()]), source_profit_log_rows: sourceProfitRecords.length };
fs.writeFileSync(path.join(__dirname, process.argv[2]), JSON.stringify(receipt, (_, value) => typeof value === 'bigint' ? value.toString() : value) + '\n');
