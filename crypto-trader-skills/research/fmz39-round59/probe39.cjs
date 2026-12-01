const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { createHash } = require('node:crypto');

const receiptName = process.argv[2];
assert.ok(/^native39-(first|repeat)\.json$/.test(receiptName));
const destination = path.join(__dirname, receiptName);
process.on('uncaughtException', (error) => {
  fs.writeFileSync(destination + '.error.txt', String(error.stack || error));
  process.exitCode = 1;
});

const digest = (input) => createHash('sha256').update(input).digest('hex');
const jobBytes = fs.readFileSync(path.join(__dirname, 'native39_job.json.gz'));
const job = JSON.parse(gunzipSync(jobBytes));
assert.equal(digest(job.source), job.source_provenance.js_sha256);
const currencies = ['BTC', 'USDT', 'USDT'];
const wallets = [{ ETH: 1, BTC: .5 }, { ETH: 1, BTC: .5, USDT: 5000 }];
const counts = { account: [0, 0, 0], ticker: [0, 0, 0], order: 0, sleep: 0, logs: 0 };
const stop = Symbol('recorded range boundary');
let tick = job.first_index;
const priorWait = [false, false, false];
let orderIntent = null;

const exchanges = job.symbols.map((symbol, i) => ({
  GetCurrency() { return symbol; },
  GetQuoteCurrency() { return currencies[i]; },
  GetAccount() {
    counts.account[i] += 1;
    const wallet = wallets[i === 0 ? 0 : 1];
    return { Stocks: wallet[symbol.split('_')[0]], Balance: wallet[currencies[i]], FrozenStocks: 0, FrozenBalance: 0 };
  },
  Go(method, ...args) {
    if (method !== 'GetTicker') {
      assert.ok(method === 'Buy' || method === 'Sell');
      assert.equal(args[0], -1);
      counts.order += 1;
      orderIntent = { tick, slot: i, method, args };
      throw stop;
    }
    counts.ticker[i] += 1;
    const [received, bid, ask] = job.tape[i][tick];
    assert.ok(received <= job.start_us + tick * job.step_us);
    assert.equal(priorWait[i], false);
    return { wait() {
      assert.deepEqual(counts.ticker, [counts.sleep + 1, counts.sleep + 1, counts.sleep + 1]);
      assert.equal(priorWait[i], false);
      priorWait[i] = true;
      return { Buy: bid / 100000000, Sell: ask / 100000000 };
    } };
  }
}));

const context = {
  exchanges, exchange: exchanges[0], _C: (fn) => fn(),
  Log() { counts.logs += 1; },
  LogProfit() { counts.logs += 1; },
  Sleep(ms) {
    assert.equal(ms, 500);
    assert.ok(priorWait.every(Boolean));
    priorWait.fill(false);
    counts.sleep += 1;
    tick += 1;
    if (tick === job.scans) throw stop;
  }
};

try {
  vm.runInNewContext(job.source + '\nmain()', context, {
    filename: 'author-fmz39.js', timeout: 90000, contextCodeGeneration: { strings: false, wasm: false }
  });
  assert.fail('Replay failed to reach the scope boundary.');
} catch (error) {
  if (error !== stop) throw error;
}

const result = {
  job_sha256: digest(jobBytes),
  source_sha256: digest(job.source),
  host_sha256: digest(fs.readFileSync(__filename)),
  source_polls: counts.sleep,
  first_index: job.first_index,
  last_index_exclusive: tick,
  counts, orderIntent,
  cutoff: orderIntent ? 'first observed order intent, no modeled fills in this probe' : 'recorded day end'
};
fs.writeFileSync(destination, JSON.stringify(result) + '\n');
