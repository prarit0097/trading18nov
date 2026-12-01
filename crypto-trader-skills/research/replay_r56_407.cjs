const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const nativeProcess = require('node:process');
const vm = require('node:vm');
const { gunzipSync } = require('node:zlib');
const engine = require('./fmz-wasm-engine.cjs');
const spotHost = require('./spot_host_407.cjs');

const read = (name) => fs.readFileSync(path.join(__dirname, name));
const sha = (data) => createHash('sha256').update(data).digest('hex');
const complete = Symbol('Completed archived window');
const FEE = 0.002;
const INITIAL = [[50000, 0], [50000, 15]];
const TYPE = Object.freeze({ buy: 1, sell: -1 });

function signedTrades(raw) {
  const records = gunzipSync(raw).toString().trim().split('\n');
  assert.equal(records.shift().trim(), 'id,timestamp,price,volume,side,rpi');
  let priorTime = 0, priorId = 0;
  return records.map((row) => {
    const [id, time, price, size, direction, rpi] = row.split(',');
    assert.ok(+id > priorId && +time >= priorTime && +price > 0 && +size > 0);
    assert.ok(direction in TYPE && ['0', '1'].includes(rpi.trim()));
    priorId = +id;
    priorTime = +time;
    return { id: +id, time: +time, price: +price, size: +size, side: TYPE[direction], rpi: rpi.trim() === '1' };
  });
}

function replay(source, template, books, trades, mode, indicator) {
  const { start, interval_ms: interval } = books[0];
  const size = books[0].rows.length;
  assert.equal(books[1].rows.length, size);
  let i = 0;
  const counts = { BOLL: 0, SMA: 0, plot: 0, plotFinite: 0, depths: [0, 0], sleep: 0 };
  const first = [];
  const sessions = {};
  const last = {};
  const host = spotHost({ books, trades, current: () => i, clock: () => start + i * interval,
    fee: FEE, initial: INITIAL });
  for (const [position, exchange] of host.exchanges.entries()) {
    exchange.GetDepth = () => {
      counts.depths[position] += 1;
      const [timestamp, observed, bid, bidSize, ask, askSize] = books[position].rows[i];
      assert.equal(timestamp, start + i * interval);
      assert.ok(observed <= timestamp && timestamp - observed < 2000);
      return { Bids: [{ Price: bid, Amount: bidSize }], Asks: [{ Price: ask, Amount: askSize }] };
    };
  }
  const exchanges = host.exchanges;
  class MarketDate extends Date {
    constructor(...args) {
      super(...(args.length ? args : [start + i * interval]));
    }
  }
  const resultOf = (key, records, build) => {
    // Only the current ratio can change within the source's sampled hour.
    const previous = last[key];
    if (previous && previous.length === records.length && Object.is(previous.value, records.at(-1))) {
      return previous.result;
    }
    const result = build();
    last[key] = { length: records.length, value: records.at(-1), result };
    return result;
  };
  const scope = {
    exchanges, exchange: exchanges[0],
    Mode: mode,
    Date: MarketDate,
    Log() {},
    _C: (fn, ...args) => fn(...args),
    _N: (number, decimals) => Math.trunc((number + Math.sign(number) * 1e-10) * 10 ** decimals) / 10 ** decimals,
    ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1,
    MAType: 0, OpMode: 0, SlidePrice: 0, MaxAmount: 5, MaxSpace: 0, RetryDelay: interval,
    Sleep(delay) {
      assert.equal(delay, interval);
      counts.sleep += 1;
      i += 1;
      if (i === size) throw complete;
      host.tick();
    },
    TA: {
      BOLL(records, n, scale) {
        counts.BOLL += 1;
        return resultOf('BOLL', records, () => indicator.TA.BOLL(records, n, scale));
      },
    },
    talib: {
      SMA(records, n) {
        counts.SMA += 1;
        const result = resultOf(`SMA${n}`, records, () => indicator.talib.SMA(records, n));
        sessions[n] = result.slice(-2);
        return result;
      },
    },
    $: {
      PlotLine(name, y, x) {
        counts.plot += 1;
        if (Number.isFinite(y)) counts.plotFinite += 1;
        if (i > 450000 && counts.BOLL > 0 && first.length === 0 && name === 'up' && Number.isFinite(y)) {
          first.push({ time: start + i * interval, x, y });
        }
      },
    },
  };
  const options = { filename: 'pinned-407.js', timeout: 130000 };
  const sandbox = vm.createContext(scope, { codeGeneration: { strings: false, wasm: false } });
  vm.runInContext(template, sandbox, options);
  for (const method of ['Sell', 'Buy']) {
    scope.$[method] = (ex, amount) => wrapped(ex, amount);
    const saved = vm.runInContext(method === 'Sell' ? 'savedSell' : 'savedBuy', sandbox, options);
    const wrapped = (ex, amount) => host.wrap(saved, { sma_10: sessions[10], sma_60: sessions[60] })(ex, amount);
  }
  try {
    vm.runInContext(source + '\nmain();', sandbox, options);
    assert.fail('The original source unexpectedly returned');
  } catch (error) {
    if (error !== complete) throw error;
  }
  assert.equal(counts.depths[0], counts.depths[1]);
  return { mode, counts, completed: i === size, first_boll_plot_sample: first, exposure: host.balances,
    calls: host.calls, orders: host.orders, fills: host.fills, cancels: host.cancels };
}

async function main() {
  await new Promise((resolve) => setTimeout(resolve, 300));
  const raw = read('407.md');
  assert.equal(sha(raw), '1ee3bc330a6eea366b2e89bf0652c13b395f19331bc915301c11245ead444397');
  const source = raw.toString('utf8').split('``` javascript\n')[1].split('\n```')[0];
  const templateRaw = read('fmz-public-spot-template.js');
  assert.equal(sha(templateRaw), '645145f2317682c13bfadf50dd35d095f7f2ccd73782e01a3d0787ec771f20e3');
  const template = templateRaw.toString() + '\nvar savedBuy = $.Buy; var savedSell = $.Sell;';
  const tapes = ['BTCUSDT', 'ETHUSDT'].map((symbol) => read(`bbo-${symbol}.json.gz`));
  const prints = ['BTCUSDT', 'ETHUSDT'].map((symbol) => read(`${symbol}_2025-05-02.csv.gz`));
  const trades = prints.map(signedTrades);
  const books = tapes.map((tape) => JSON.parse(gunzipSync(tape)));
  assert.equal(books[0].start, books[1].start);
  assert.equal(books[0].end_exclusive, books[1].end_exclusive);
  assert.equal(books[0].interval_ms, books[1].interval_ms);
  let networkCalls = 0;
  global.__offlineProbe = () => { networkCalls += 1; throw Error('Offline indicator check'); };
  const context = engine.VCtx({ start: '2025-04-29 04:00:00', end: '2025-05-03 00:00:00',
    period: '1m', basePeriod: '1m', exchanges: [{ eid: 'Bybit', currency: 'BTC_USDT' }] });
  try {
    assert.equal(typeof context.scope.talib.SMA, 'function');
    assert.equal(typeof context.scope.TA.BOLL, 'function');
    const output = {
      source_sha256: sha(Buffer.from(source)), document_sha256: sha(raw),
      worker_sha256: sha(read(path.basename(__filename))), engine_sha256: sha(read('fmz-wasm-engine.cjs')),
      host_sha256: sha(read('spot_host_407.cjs')), template_sha256: sha(templateRaw),
      signed_sha256: prints.map(sha), signed_counts: trades.map((tape) => tape.length),
      starting_balances: INITIAL, fee: FEE,
      tapes: books.map(({ rows, ...metadata }, i) => ({ ...metadata, samples: rows.length, sha256: sha(tapes[i]) })),
      runs: [0, 1].map((mode) => replay(source, template, books, trades, mode, context.scope)),
    };
    assert.equal(networkCalls, 0);
    assert.ok(output.runs[0].completed && output.runs[0].orders.length === 0 && output.runs[0].counts.BOLL > 0);
    fs.writeFileSync(path.join(__dirname, nativeProcess.argv[2]), JSON.stringify(output, null, 2) + '\n');
  } finally {
    context.Join();
  }
}

main().catch((error) => {
  fs.writeFileSync(path.join(__dirname, '407-error.txt'), String(error.stack || error) + '\n');
  nativeProcess.exitCode = 1;
});
