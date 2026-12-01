const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { runInNewContext } = require('node:vm');

const document = readFileSync(process.argv[2]);
const digest = createHash('sha256').update(document).digest('hex');
assert.equal(digest, '6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f');
const js = document.toString('utf8').split(/``` javascript\r?\n/)[1].split(/\r?\n```/)[0];

function exercise(currency) {
  const reachedOrder = Symbol('intent captured');
  const marketReads = [];
  const intents = [];
  const market = {
    GetName: () => 'offline diagnostic',
    GetCurrency: () => currency,
    GetAccount: () => ({ Balance: 1, FrozenBalance: 0, Stocks: 0, FrozenStocks: 0 }),
    GetTicker: () => ({ Last: 30 }),
    GetDepth: () => {
      marketReads.push('depth');
      return { Asks: [{ Price: 30.4 }], Bids: [{ Price: 29.8 }] };
    },
    GetRecords: () => Array.from({ length: 51 }, (_, i) => ({ Time: i * 60000, High: 30.15, Low: 30.05, Close: 30.1 })),
    Buy: (price, quantity) => {
      intents.push({ side: 'buy', price, quantity });
      throw reachedOrder;
    },
  };
  const scope = {
    market, _CDelay() {}, Sleep() {}, Log() {}, _C: (call, ...args) => call(...args),
    _N: (value, decimals) => Number(value.toFixed(decimals)),
    TA: { ATR: () => [0.1, 0.1], Highest: () => 30.15, Lowest: () => 30.05,
      RSI: (_, n) => n === 6 ? [50, 51, 52, 53, 54, 56] : [40, 41, 42, 43, 44, 45] },
  };
  try {
    runInNewContext(js + '\nconst trial = ExchangProcessor.createNew(market); trial.init_obj(); trial.work();', scope,
      { filename: 'pinned-831.js', timeout: 2000, contextCodeGeneration: { strings: false, wasm: false } });
  } catch (error) {
    if (error !== reachedOrder) throw error;
  }
  assert.deepEqual(marketReads, ['depth']);
  return { currency, depth_reads: marketReads.length, order_intents: intents };
}

const checks = ['BTC_BCH', 'ETH_BCH', 'BTC_USDT', 'ETH_USDT', 'BCH_BTC'].map(exercise);
for (const check of checks) {
  const expected = ['BTC_BCH', 'ETH_BCH'].includes(check.currency)
    ? [{ side: 'buy', price: 30, quantity: 0.03166667 }]
    : [];
  assert.deepEqual(check.order_intents, expected);
}
const output = { document_sha256: digest, source_sha256: createHash('sha256').update(js).digest('hex'), checks,
  scope: 'Positive-signal synthetic branch control. No venue requests, fills, executions, positions, or performance.' };
writeFileSync(process.argv[3], JSON.stringify(output, null, 2) + '\n');
