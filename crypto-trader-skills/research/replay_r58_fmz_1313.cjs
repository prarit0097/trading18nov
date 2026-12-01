const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { basename, join } = require('node:path');
const { gunzipSync } = require('node:zlib');
const vm = require('node:vm');

const FEE = 0.002;
const SEED = { cash: 50000, stock: 4 };
const MIN_NOTIONAL = 5;
const complete = Symbol('Recorded evidence window complete');
const read = (name) => readFileSync(join(__dirname, name));
const sha = (raw) => createHash('sha256').update(raw).digest('hex');
const roundDown = (x, tick) => Math.floor(x / tick + 1e-8) * tick;

function run(tape, mode, source, args) {
  const { records, end, quote_lattice: tick, symbol } = tape;
  const baseStep = symbol === 'BTCUSDT' ? 0.000001 : 0.00001;
  const wallet = { ...SEED };
  const admissions = [], filled = [], reported = [], storage = new Map();
  let i = 0, active;

  function submit(side, askedPrice, askedQty) {
    assert.equal(active, undefined);
    const [time, bookTime, , , , bids, asks] = records[i];
    const nearest = Math.round(askedPrice / tick) * tick;
    const price = mode === 'tick-respecting requests' ? nearest : roundDown(askedPrice, tick);
    const qty = roundDown(askedQty, baseStep);
    const order = { id: admissions.length + 1, time, bookTime, side, askedPrice, askedQty, price, qty,
      gross: 0, fees: 0, filled: 0, status: 0 };
    admissions.push(order);
    if (mode === 'tick-respecting requests' && Math.abs(nearest - askedPrice) > 1e-7) {
      order.rejected = 'off observed price lattice';
    } else if (qty < baseStep || qty * price < MIN_NOTIONAL) {
      order.rejected = 'modeled minimum notional';
    } else if ((side === 1 && qty * price * (1 + FEE) > wallet.cash + 1e-8)
      || (side === -1 && qty > wallet.stock + 1e-10)) {
      order.rejected = 'insufficient available modeled balance';
    }
    if (order.rejected) return null;

    let open = qty;
    const levels = side === 1 ? asks : bids;
    for (const [level, size] of levels) {
      if ((level - price) * side > 1e-8 || open < 1e-12) break;
      const matched = Math.min(open, size);
      const value = level * matched;
      const fee = value * FEE;
      open -= matched;
      order.gross += value;
      order.fees += fee;
      order.filled += matched;
      wallet.cash -= value * side + fee;
      wallet.stock += matched * side;
      filled.push({ order: order.id, time, level, matched, fee });
    }
    assert.ok(wallet.cash >= -1e-8 && wallet.stock >= -1e-10);
    if (open < 1e-12) order.status = 1;
    else active = order;
    return order.id;
  }
  const exchange = {
    GetName: () => 'Bybit',
    GetCurrency: () => symbol === 'BTCUSDT' ? 'BTC_USDT' : 'ETH_USDT',
    IO: (route) => { assert.equal(route, 'websocket'); return true; },
    GetAccount: () => ({ Balance: wallet.cash, Stocks: wallet.stock, FrozenBalance: 0, FrozenStocks: 0 }),
    GetTicker: () => ({ Last: records[i][3] }),
    GetOrders: () => active ? [{ Id: active.id }] : [],
    CancelOrder(id) {
      assert.ok(active && active.id === id);
      active.status = 2;
      active = undefined;
      return true;
    },
    GetOrder(id) {
      const order = admissions[id - 1];
      assert.equal(order.id, id);
      assert.ok(!order.rejected);
      return { Id: id, Status: order.status, DealAmount: order.filled,
        Price: order.price, AvgPrice: order.filled ? order.gross / order.filled : 0,
        Type: order.side === 1 ? 0 : 1 };
    },
    Buy: (price, qty) => submit(1, price, qty),
    Sell: (price, qty) => submit(-1, price, qty),
  };
  const scope = {
    ...args, exchange, ORDER_TYPE_BUY: 0, ORDER_STATE_CLOSED: 1, Log() {}, LogStatus() {},
    LogProfit(pnl) { reported.push([records[i][0], pnl, scope.stockHold, scope.moneyHold]); },
    EnableLogLocal: (enabled) => assert.equal(enabled, true),
    SetFailover: (enabled) => assert.equal(enabled, true),
    _G(name, ...values) {
      if (values.length) storage.set(name, values[0]);
      return storage.get(name) ?? null;
    },
    Sleep(delay) {
      assert.equal(delay, tape.interval);
      assert.equal(active, undefined);
      i += 1;
      if (i === records.length) throw complete;
    },
  };
  const context = vm.createContext(scope, { codeGeneration: { strings: false, wasm: false } });
  const options = { filename: 'pinned-fmz-1313.js', timeout: 60000 };
  try {
    vm.runInContext(source + '\nmain();', context, options);
    assert.fail('Archived strategy returned before the scheduled end');
  } catch (error) {
    if (error !== complete) throw error;
  }
  vm.runInContext('onexit();', context, options);
  assert.equal(reported.length, records.length);
  return { symbol, mode, tick, baseStep, end, admissions, filled, reported, cash: wallet.cash,
    inventory: wallet.stock, storedInventory: storage.get('StockHold'), storedCash: storage.get('MoneyHold') };
}

const doc = read('1313.md');
assert.equal(sha(doc), 'efc92e109ad9ef2971a923be81ced1906e2f02563aa92e636a7c8dacaf297c56');
const source = doc.toString('utf8').split('``` javascript\n')[1].split('\n```')[0];
const argsRaw = read('author-1313-args.json');
const args = Object.fromEntries(Object.entries(JSON.parse(argsRaw)).map(([label, value]) => [label.split('@')[0], value]));
assert.deepEqual(args, { UseAccount: true, InitMoney: 10000, InitStock: 5, StockRatio: 0.418,
  InvestInterval: 1, ErrorInterval: 300, SlidePrice: 0.01 });
const report = { document_sha256: sha(doc), source_sha256: sha(Buffer.from(source)), args,
  publisher_parameters_sha256: sha(argsRaw), worker_sha256: sha(read(basename(__filename))), initial: SEED, fee_per_side: FEE,
  minimum_notional: MIN_NOTIONAL, market_inputs: [], runs: [] };
for (const symbol of ['BTCUSDT', 'ETHUSDT']) {
  const data = read(`${symbol}-book-latest.json.gz`);
  const market = JSON.parse(gunzipSync(data));
  const { records, ...metadata } = market;
  assert.equal(symbol, market.symbol);
  report.market_inputs.push({ ...metadata, sample_count: records.length, sha256: sha(data) });
  report.runs.push(run(market, 'tick-respecting requests', source, args));
  if (market.quote_lattice > args.SlidePrice) {
    report.runs.push(run(market, 'adapter floors the price', source, args));
  }
}
writeFileSync(join(__dirname, process.argv[2]), JSON.stringify(report, null, 2) + '\n');
