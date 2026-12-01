const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { basename, join } = require('node:path');
const { gunzipSync } = require('node:zlib');
const vm = require('node:vm');
const spotHost = require('./spot_host_407.cjs');

const read = (file) => readFileSync(join(__dirname, file));
const sha = (bytes) => createHash('sha256').update(bytes).digest('hex');
const DAYS = ['2025-04-29', '2025-04-30', '2025-05-01', '2025-05-02'];
const ASSETS = ['BTCUSDT', 'ETHUSDT'];
const PARAMETERS = { _StopWin: 500, _StopLoss: 500, _FirstAmount: 0.01, _MaxGear: 8 };
const COLLATERAL = [50000, 4];
const FEE = 0.002;
const complete = Symbol('Replay reached its published cutoff');

function loadPrints(symbol, start, end) {
  const evidence = [], trades = [];
  for (const day of DAYS) {
    const file = `${symbol}_${day}.csv.gz`;
    const raw = read(file);
    const lines = gunzipSync(raw).toString().trim().split('\n');
    assert.equal(lines.shift().trim(), 'id,timestamp,price,volume,side,rpi');
    let seen = 0, lastTime = 0, lastId = 0;
    for (const line of lines) {
      const [id, time, price, size, side, rpi] = line.trim().split(',');
      assert.ok(+id > lastId && +time >= lastTime && +price > 0 && +size > 0);
      assert.ok(['buy', 'sell'].includes(side) && ['0', '1'].includes(rpi));
      lastId = +id;
      lastTime = +time;
      if (start <= +time && +time < end) {
        trades.push({ id: +id, time: +time, price: +price, size: +size, side: side === 'buy' ? 1 : -1, rpi: rpi === '1' });
        seen++;
      }
    }
    evidence.push({ file, sha256: sha(raw), rows: lines.length, in_window: seen });
  }
  return { evidence, trades };
}

function run(asset, source, template) {
  const symbol = ASSETS[asset];
  const tape = read(`bbo-${symbol}.json.gz`);
  const book = JSON.parse(gunzipSync(tape));
  const { start, end_exclusive: end, interval_ms: step, rows } = book;
  assert.equal(step, 500);
  const prints = loadPrints(symbol, start, end);
  let index = 0, currentSourceBid = null;
  const clock = () => start + index * step;
  const host = spotHost({ books: [book, book], trades: asset === 0 ? [prints.trades, []] : [[], prints.trades],
    current: () => index, clock, fee: FEE, initial: [COLLATERAL, COLLATERAL] });
  const exchange = host.exchanges[asset];
  const sourceTicker = exchange.GetTicker;
  exchange.GetTicker = () => {
    const row = rows[index];
    assert.equal(row[0], clock());
    assert.ok(0 <= clock() - row[1] && clock() - row[1] < 2000);
    const ticker = sourceTicker();
    currentSourceBid = ticker.Buy;
    return ticker;
  };
  function sleep(delay) {
    assert.equal(delay, step);
    index++;
    if (index === rows.length) throw complete;
    host.tick();
  }
  const scope = {
    exchange, $: {}, TA: {}, talib: {}, MAType: 0, Log() {}, LogStatus() {},
    _D: () => new Date(clock()).toISOString(), _C: (fn, ...args) => fn(...args),
    _N: (number, decimals) => Math.trunc((number + Math.sign(number) * 1e-10) * 10 ** decimals) / 10 ** decimals,
    ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1,
    OpMode: 0, SlidePrice: 0, MaxAmount: 5, MaxSpace: 0, RetryDelay: step,
    Sleep: sleep, ...PARAMETERS,
  };
  const context = vm.createContext(scope, { codeGeneration: { strings: false, wasm: false } });
  vm.runInContext(template, context, { filename: 'pinned-FMZ-spot-library.js', timeout: 10000 });
  for (const name of ['Buy', 'Sell']) {
    const templateMethod = scope.$[name];
    scope.$[name] = (amount) => {
      assert.equal(typeof amount, 'number');
      return host.wrap(templateMethod, { side: name, bid: currentSourceBid, state: { ...scope.hold }, gear: scope._Gear })(exchange, amount);
    };
  }
  try {
    vm.runInContext(source + '\nmain();', context, { filename: 'pinned-FMZ-22.js', timeout: 130000 });
    assert.fail('Source returned unexpectedly');
  } catch (error) {
    if (error !== complete) throw error;
  }
  const { rows: _, ...metadata } = book;
  return { symbol, asset, book: { ...metadata, sha256: sha(tape), sample_count: rows.length }, prints: prints.evidence,
    finished: clock(), source_hold: scope.hold, source_gear: scope._Gear, orders: host.orders,
    calls: host.calls, fills: host.fills, cancels: host.cancels, ending: host.balances[asset] };
}

const document = read('22.md');
assert.equal(sha(document), 'e5e50945b6d80fc304a9b646f2a1293acf5fb2927c9912a960842c98ae54bfbe');
const source = document.toString('utf8').split('``` javascript\n')[1].split('\n```')[0];
const template = read('fmz-public-spot-template.js');
assert.equal(sha(template), '645145f2317682c13bfadf50dd35d095f7f2ccd73782e01a3d0787ec771f20e3');
const report = {
  params: PARAMETERS, wallet: COLLATERAL, fee_per_side: FEE,
  source_sha256: sha(Buffer.from(source)), document_sha256: sha(document), template_sha256: sha(template),
  worker_sha256: sha(read(basename(__filename))), host_sha256: sha(read('spot_host_407.cjs')),
  runs: ASSETS.map((symbol, asset) => run(asset, source, template.toString('utf8'))),
};
writeFileSync(join(__dirname, process.argv[2]), JSON.stringify(report, null, 2) + '\n');
