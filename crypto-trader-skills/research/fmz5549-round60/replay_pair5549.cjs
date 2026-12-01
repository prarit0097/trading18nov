const assert = require('node:assert/strict');
const fs = require('node:fs');
const { createHash } = require('node:crypto');
const path = require('node:path');
const vm = require('node:vm');
const { gunzipSync } = require('node:zlib');

const read = f => fs.readFileSync(path.join(__dirname, f));
const sha = data => createHash('sha256').update(data).digest('hex');
const output = process.argv[2];
assert.match(output, /^pair5549-(first|repeat)\.json$/);
process.on('uncaughtException', error => {
  fs.writeFileSync(path.join(__dirname, `${output}.error.txt`), String(error.stack || error));
  process.exitCode = 1;
});
const raw = read('pair5549-input.json.gz');
const job = JSON.parse(gunzipSync(raw));
assert.equal(sha(job.source.code), job.source.body_sha256);
const SNAP = Symbol('replay reached the dated cutoff');
const labels = { 'BTC_USDT.swap': 'BTC-USDT-SWAP', 'ETH_USDT.swap': 'ETH-USDT-SWAP' };
const convert = (value, digits = 4) => Math.trunc(value * 10 ** digits + Math.sign(value) * 1e-9) / 10 ** digits;

function replay(name, pct, forming) {
  const positions = {}, cfg = {}, placed = new Map(), data = new Map(), store = new Map();
  for (const [pair, id] of Object.entries(labels)) {
    const m = job.market[id];
    data.set(pair, m);
    cfg[pair] = { CtVal: +m.contract, PricePrecision: m.price_precision, AmountPrecision: m.amount_precision };
    positions[pair] = { qty: 0, avg: 0 };
  }
  const orders = [], fills = [], cancellations = [], ratioReads = [], snapshots = [], values = [];
  let i = 0, cash = job.seed_cash, realized = 0, fees = 0;
  const ms = () => job.clock[i] / 1000;
  const events = pair => data.get(pair).polls[i];
  const mark = pair => events(pair)[3][1];

  function equity() {
    return cash + Object.entries(positions).reduce((sum, [pair, p]) => sum + p.qty * (mark(pair) - p.avg) * cfg[pair].CtVal, 0);
  }

  function reserved(pair, newQty, price) {
    return Object.entries(positions).reduce((sum, [name, p]) => sum + (name === pair
      ? Math.abs(newQty) * price : Math.abs(p.qty) * mark(name)) * cfg[name].CtVal, 0);
  }

  function apply(order, price, qty) {
    const { pair, side } = order;
    const p = positions[pair], unit = cfg[pair].CtVal;
    const closed = p.qty * side < 0 ? Math.min(Math.abs(p.qty), qty) : 0;
    const before = p.qty;
    const gross = closed * (price - p.avg) * -side * unit;
    const fee = qty * price * job.fee * unit;
    const next = convert(before + side * qty, cfg[pair].AmountPrecision);
    if (!next) p.avg = 0;
    else if (next * before <= 0) p.avg = price;
    else if (before * side > 0) p.avg = (Math.abs(before) * p.avg + qty * price) / Math.abs(next);
    p.qty = next;
    cash += gross - fee;
    realized += gross;
    fees += fee;
    fills.push({ order: order.id, pair, side, price, qty, gross, fee, closed, after: next });
  }

  const exchange = {
    GetName: () => 'Futures_OKCoin',
    GetMarkets: () => cfg,
    GetAccount: () => ({ Balance: cash, Info: { data: [{ totalEq: String(equity()) }] } }),
    GetPosition(pair) {
      const p = positions[pair];
      return p.qty ? [{ Amount: Math.abs(p.qty), Price: p.avg, Type: p.qty > 0 ? 0 : 1,
        Profit: p.qty * (mark(pair) - p.avg) * cfg[pair].CtVal }] : [];
    },
    GetRecords(pair, period, count) {
      assert.equal(period, 3600);
      assert.equal(count, job.scenario.N);
      const now = ms();
      const records = data.get(pair).hourly.filter(candle => candle[0] + 3_600_000 <= now);
      if (forming) {
        const [, exchangeUs, price] = events(pair)[2];
        const hour = Math.floor(now / 3_600_000) * 3_600_000;
        assert.ok(exchangeUs / 1000 >= hour && exchangeUs / 1000 <= now);
        records.push([hour, price]);
      }
      const selected = records.slice(-count);
      assert.equal(selected.length, count);
      ratioReads.push([i, pair, selected.at(0)[0], selected.at(-1)]);
      return selected.map(([Time, Close]) => ({ Time, Close }));
    },
    GetTicker(pair) {
      const [, quote, trade] = events(pair);
      return { Buy: quote[1], Sell: quote[2], Last: trade[2] };
    },
    CreateOrder(pair, direction, limit, qty) {
      assert.ok(['buy', 'sell'].includes(direction));
      const side = direction === 'buy' ? 1 : -1;
      const order = { id: orders.length + 1, i, pair, side, limit, qty, remaining: qty };
      orders.push(order);
      const [book, , , , cap] = events(pair);
      const unit = cfg[pair].CtVal;
      const position = positions[pair];
      if (qty < +data.get(pair).minimum - 1e-8) order.reject = 'order minimum';
      else if ((side > 0 && limit > cap[2]) || (side < 0 && limit < cap[1])) order.reject = 'causal venue price cap';
      else if (Math.abs(position.qty + side * qty) > Math.abs(position.qty) &&
        reserved(pair, position.qty + side * qty, limit) + qty * limit * unit * job.fee > equity()) order.reject = 'modeled margin';
      if (order.reject) return null;
      assert.ok(!placed.has(pair));
      const selected = book[1][side > 0 ? 1 : 0];
      for (const [price, amount] of selected) {
        if ((price - limit) * side > 0 || order.remaining < 1e-8) break;
        const got = Math.min(amount, order.remaining);
        if (got) apply(order, price, got);
        order.remaining = Math.max(0, convert(order.remaining - got, cfg[pair].AmountPrecision));
      }
      assert.ok(!order.remaining || selected.length < 5 || (selected.at(-1)[0] - limit) * side > 0);
      placed.set(pair, order);
      return order.id;
    },
    CancelOrder(id) {
      const o = orders[id - 1];
      assert.equal(placed.get(o.pair), o);
      cancellations.push([i, id, o.remaining]);
      placed.delete(o.pair);
      return o.remaining > 0;
    },
  };
  const scope = {
    ...job.scenario, Pct: pct, exchange, Date: { now: ms }, _C: (call, ...args) => call(...args), _N: convert,
    _G(key, ...vals) { if (vals.length) store.set(key, vals[0]); return store.get(key) ?? null; },
    LogProfit(amount) { values.push([i, amount]); },
    LogStatus(payload) { assert.ok(payload.startsWith('`')); },
    Sleep(seconds) {
      assert.equal(seconds, job.scenario.Interval * 1000);
      assert.equal(placed.size, 0);
      snapshots.push([equity(), cash, realized, fees, ...Object.values(positions).map(p => [p.qty, p.avg])]);
      if (++i === job.clock.length) throw SNAP;
    },
  };
  try {
    vm.runInNewContext(`${job.source.code}\nmain()`, scope, { timeout: 90000, contextCodeGeneration: { strings: false, wasm: false } });
    assert.fail('Unexpected early strategy exit');
  } catch (error) { if (error !== SNAP) throw error; }
  return { name, pct, forming, orders, fills, cancellations, ratioReads, snapshots, values, positions, cash, realized, fees };
}

const cases = [replay('Publisher settings, forming H1', job.scenario.Pct, true),
  replay('Tutorial grid sensitivity, forming H1', 0.001, true),
  replay('Tutorial grid sensitivity, completed H1', 0.001, false)];
const digest = { input: sha(raw), worker: sha(read(path.basename(__filename))) };
fs.writeFileSync(path.join(__dirname, output), JSON.stringify({ digest, cases }) + '\n');
