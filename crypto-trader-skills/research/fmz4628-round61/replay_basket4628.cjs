const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const vm = require('node:vm');
const { gunzipSync } = require('node:zlib');

const output = process.argv[2];
assert.match(output, /^basket4628-(first|repeat)\.json$/);
const read = name => fs.readFileSync(path.join(__dirname, name));
const sha = blob => createHash('sha256').update(blob).digest('hex');
const tape = read('basket4628-tape.json.gz');
const job = JSON.parse(gunzipSync(tape));
assert.equal(sha(job.source.code), job.source.js_sha256);
process.on('uncaughtException', error => {
  fs.writeFileSync(path.join(__dirname, `${output}.error.txt`), String(error.stack || error));
  process.exitCode = 1;
});

const stop = Symbol('recorded window complete');
const feeRate = job.fee_bps / 10000;
const seed = 1;
const money = x => Math.round(x * 1e12) / 1e12;

function at(series, time) {
  let low = 0, high = series.length;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (series[mid][0] <= time) low = mid + 1;
    else high = mid;
  }
  assert.ok(low > 0);
  return series[low - 1];
}

function replay(name, weights) {
  let now = job.start_us, cash = seed;
  const stock = {}, init = {};
  const orders = [], filled = [], acts = [], marks = [], reads = [], accounts = [];
  const pending = new Map();
  const event = (coin, kind) => at(job.markets[coin].tape[kind], now);

  for (const [idx, coin] of job.coins.entries()) {
    const startPrice = event(coin, 'trades')[2];
    const step = job.markets[coin].quantity_lattice;
    stock[coin] = money(Math.floor(seed * weights[idx] / startPrice / step) * step);
    cash -= stock[coin] * startPrice;
    init[coin] = [stock[coin], startPrice];
  }
  const opening = { cash, assets: init, equity: seed, weights };

  function submit(coin, side, limit, quantity) {
    const step = job.markets[coin].quantity_lattice;
    const qty = money(Math.floor((quantity + 1e-12) / step) * step);
    const o = { id: orders.length + 1, now, coin, side, limit, requested: quantity, qty, left: qty };
    orders.push(o);
    acts.push(['send', now, o.id]);
    const own = pending.get(coin);
    assert.equal(own, undefined);
    if (qty <= 0 || limit * qty < job.min_order_btc) o.reject = 'modeled minimum';
    else if ((side > 0 && limit * qty * (1 + feeRate) > cash + 1e-12) || (side < 0 && qty > stock[coin] + 1e-12)) o.reject = 'shared wallet balance';
    if (o.reject) return null;

    const row = event(coin, 'book_snapshot_5');
    const opposing = row[side > 0 ? 3 : 2];
    for (const [price, cap] of opposing) {
      if (o.left <= 1e-12 || (price - limit) * side > 1e-12) break;
      const qty = Math.min(cap, o.left);
      if (qty <= 0) continue;
      const charge = qty * price * feeRate;
      cash -= qty * price * side + charge;
      stock[coin] = money(stock[coin] + qty * side);
      o.left = money(o.left - qty);
      filled.push([o.id, now, coin, side, price, qty, charge, row[0], cap]);
      assert.ok(cash >= -1e-12 && stock[coin] >= -1e-12);
    }
    assert.ok(o.left <= 1e-12 || opposing.length < 5 || (opposing.at(-1)[0] - limit) * side > 1e-12);
    if (o.left > 1e-12) pending.set(coin, o);
    return o.id;
  }

  const exchanges = job.coins.map(coin => ({
    GetCurrency: () => `${coin}_BTC`,
    GetAccount() {
      assert.equal(pending.size, 0);
      accounts.push([now, coin, cash, stock[coin]]);
      return { Balance: cash, FrozenBalance: 0, Stocks: stock[coin], FrozenStocks: 0 };
    },
    GetTicker() {
      const q = event(coin, 'quotes'), t = event(coin, 'trades');
      reads.push([now, coin, q[0], q[2], q[3], t[0], t[2], t[3]]);
      return { Last: t[2], Buy: q[2], Sell: q[3] };
    },
    GetOrders: () => pending.has(coin) ? [{ Id: pending.get(coin).id }] : [],
    CancelOrder(id) {
      const p = pending.get(coin);
      assert.equal(p.id, id);
      acts.push(['cancel', now, id, p.left]);
      return pending.delete(coin);
    },
    Buy: (p, q) => submit(coin, 1, p, q),
    Sell: (p, q) => submit(coin, -1, p, q),
  }));

  function mark() {
    const prices = job.coins.map(coin => event(coin, 'trades')[2]);
    const total = cash + job.coins.reduce((value, coin, index) => value + stock[coin] * prices[index], 0);
    marks.push([now, total, cash, ...prices, ...job.coins.map(coin => stock[coin])]);
  }

  const scope = {
    ...job.source.params, exchanges, math: { sum: values => values.reduce((sum, x) => sum + x, 0) },
    _C: fn => fn(), _D: () => new Date(now / 1000).toISOString(),
    _N: (x, n) => Math.trunc(x * 10 ** n) / 10 ** n,
    LogStatus() {},
    Sleep(ms) {
      assert.ok([300, 1000, 10000].includes(ms));
      mark();
      now += ms * 1000;
      if (now >= job.end_us) throw stop;
    },
  };
  try {
    vm.runInNewContext(`${job.source.code}\nmain()`, scope, { timeout: 90_000, contextCodeGeneration: { strings: false, wasm: false } });
    assert.fail('Unexpected author code exit');
  } catch (error) { if (error !== stop) throw error; }
  assert.equal(pending.size, 0);
  return { name, opening, orders, filled, acts, marks, reads, accounts, end_cash: cash, end_stock: stock };
}

const cases = [replay('Near target starting weights', [.25, .25, .25]), replay('Imbalanced starting weights', [.45, .15, .15])];
const receipt = { tape_sha256: sha(tape), worker_sha256: sha(read(path.basename(__filename))), cases };
fs.writeFileSync(path.join(__dirname, output), JSON.stringify(receipt) + '\n');
