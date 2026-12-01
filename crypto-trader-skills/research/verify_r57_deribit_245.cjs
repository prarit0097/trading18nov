'use strict';

const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');

const root = process.argv[2] || __dirname;
const sha = (value) => createHash('sha256').update(value).digest('hex');
const read = (name) => readFileSync(join(root, name));
const raw = read('245.md');
const expected = 'bb35f9fe6b680d8df2497d738d831c35c1cf48098052159556f9a12a290f1810';
assert.equal(sha(raw), expected);
const source = /``` javascript\r?\n([\s\S]+?)```/.exec(raw.toString('utf8'))[1];
assert.equal((source.match(/m1\.e\.(Buy|Sell)\(/g) || []).length, 2);

const option = {
  instrument_name: 'BTC-25JUN21-12000-C', mark_price: 0.7939897,
  direction: 'buy', size: 0.1, delta: 0.09963, index_price: 55194.08,
  average_price: 0.8155, settlement_price: 0.78763886,
  average_price_usd: 46067.8, total_profit_loss: -0.00215103,
};
const quote = { instrument_name: 'BTC-PERPETUAL', bid_price: 55240, ask_price: 55240.5 };
const defaultThreshold = 1;
const example = '2021-03-29 10:09:46';
const base = 'https://test.deribit.com';
const archive = 'https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/Deribit%E6%9C%9F%E6%9D%83Delta%E5%8A%A8%E6%80%81%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5%E6%95%99%E5%AD%A6.md';

function run(label, delta, command = null, available = true) {
  const calls = [];
  const intents = [];
  const status = [];
  const finished = new Error('One checked iteration finished');
  const makeStub = (slot) => {
    let instrument;
    let direction;
    const order = (kind, price, amount) => {
      intents.push({ slot, instrument, direction, kind, price, amount });
    };
    return {
      GetName: () => 'Futures_Deribit',
      GetLabel: () => slot,
      SetBase: (value) => { assert.equal(value, base); calls.push([slot, 'SetBase']); },
      IO: (api, method, url, params) => {
        assert.equal(api, 'api');
        assert.equal(method, 'GET');
        assert.equal(url, '/api/v2/private/get_positions');
        assert.equal(params, 'currency=BTC&kind=' + slot);
        calls.push([slot, 'IO:get_positions']);
        return { result: slot === 'option' ? [option] : [] };
      },
      SetCurrency: (value) => { assert.equal(value, 'BTC_USD'); calls.push([slot, 'SetCurrency']); },
      GetAccount: () => {
        assert.equal(slot, 'option');
        calls.push([slot, 'GetAccount']);
        return available ? { Info: { result: { delta_total: delta } } } : null;
      },
      SetContractType: (value) => { instrument = value; },
      SetDirection: (value) => { direction = value; },
      Buy: (...args) => order('buy', ...args),
      Sell: (...args) => order('sell', ...args),
    };
  };
  const sandbox = vm.createContext({
    exchanges: ['option', 'future'].map(makeStub),
    isResetLog: true, isTestNet: true, testNetBase: base, hedgeDeltaStep: defaultThreshold,
    _: { each: (items, callback) => items.forEach(callback), contains: (items, value) => items.includes(value) },
    LogReset: () => calls.push(['LogReset']),
    HttpQuery: (value) => {
      const url = new URL(value);
      assert.equal(url.origin, base);
      assert.equal(url.pathname, '/api/v2/public/get_book_summary_by_currency');
      assert.equal(url.searchParams.get('currency'), 'BTC');
      const side = url.searchParams.get('kind');
      assert.ok(side === 'option' || side === 'future');
      calls.push(['HttpQuery', side]);
      return JSON.stringify({ result: side === 'option' ? [] : [quote] });
    },
    GetCommand: () => { calls.push(['GetCommand', command]); return command; },
    Log: () => {},
    LogStatus: (...args) => status.push(args.slice(0, 4)),
    _D: () => example,
    _N: (value, precision) => {
      assert.equal(precision, -1);
      return Math.trunc(value / 10) * 10;
    },
    Sleep: (milliseconds) => { calls.push(['Sleep', milliseconds]); throw finished; },
  }, { codeGeneration: { strings: false, wasm: false } });
  assert.throws(() => vm.runInContext(source + '\nmain();', sandbox, { timeout: 1000 }), (err) => err === finished);
  return { label, delta, command, status, calls, intents };
}

const runs = [
  run('Published snapshot plus archived settings', -0.0008),
  run('Published logged +0.0023 delta plus archived settings, later quote', 0.0023),
  run('Constructed threshold control, published snapshot quote', 0.0023, 'setHedgeDeltaStep:0.002'),
  run('Constructed threshold control, published snapshot quote', -0.0021, 'setHedgeDeltaStep:0.002'),
  run('Constructed strict boundary, published snapshot quote', 0.0021, 'setHedgeDeltaStep:0.0021'),
  run('Constructed unavailable private account control', 0.0023, 'setHedgeDeltaStep:0.002', false),
];
assert.deepEqual(runs.map((r) => r.intents.map((i) => [i.kind, i.amount])), [[], [], [['sell', 120]], [['buy', 110]], [], []]);
assert.deepEqual(runs.at(-1).calls.at(-1), ['Sleep', 5000]);
assert.ok(runs.every((r) => r.intents.every((i) => i.slot === 'future' && i.price === -1)));

const settings = '16c49f761a23fc53aa69.png';
const position = '16806ec80698979af056.png';
const orders = '162429aeab6320f7423f.png';
const screenshotHashes = {
  [settings]: '8e6af4dbb255451ba537355632a15ad9914501eb31d8441eb97224d3f24fbcfe',
  [position]: 'a7f2c95844cec5463d5c36d1ee85f6a90150f4a0982b0ade7199fbcd9f4bab4e',
  [orders]: '0a912609d43cee246343ca92a61d5cc976ea4a5b23f88675c5c59b82948e540d',
};
const screenshotEvidence = Object.entries(screenshotHashes).map(([file, hash]) => {
  assert.equal(sha(read(file)), hash);
  return { url: `https://www.fmz.com/upload/asset/${file}`, sha256: hash };
});

const report = {
  schema: 'FMZ published Deribit testnet evidence and isolated decision check',
  coverage: [[245, 'Pending · original Deribit account delta, commands and fills',
    'The published teaching example uses Deribit testnet by default. Three submitted hedge orders and one later marked option snapshot survive. The logged orders imply an effective threshold below the published default. The original command, account-delta and fill or settlement timeline are missing, and the screenshots do not establish a shared Deribit subaccount.']],
  results: [],
  proof: { raw_source: archive, raw_sha256: expected, javascript_sha256: sha(source),
    verifier_sha256: sha(readFileSync(__filename)) },
  sources: {
    author: 'https://www.fmz.com/strategy/265090', tutorial: 'https://www.fmz.com/bbs-topic/6726',
    delta_semantics: 'https://docs.deribit.com/api-reference/account-management/private-get_account_summary',
    rounding_semantics: 'https://www.fmz.com/bbs-topic/5447',
    public_market_archive: 'https://docs.tardis.dev/historical-data-details/deribit',
    screenshots: screenshotEvidence,
  },
  observed: {
    archived_defaults: { isTestNet: true, testNetBase: base, hedgeDeltaStep: defaultThreshold, isResetLog: true,
      command_default: { setContractType: '', buyOption: '', sellOption: '', setHedgeDeltaStep: 1 } },
    source_display_timezone: null,
    position_snapshot: { displayed_time: example, sum_delta: -0.0008, perpetual_bbo: quote, option_position: option },
    hedge_log: [
      { displayed_time: '2021-03-28 02:22:54', reported_delta: 0.0023, side: 'sell', market_order_usd: 120 },
      { displayed_time: '2021-03-28 04:23:46', reported_delta: -0.0021, side: 'buy', market_order_usd: 110 },
      { displayed_time: '2021-03-28 04:50:38', reported_delta: 0.0021, side: 'sell', market_order_usd: 120 },
    ],
    unrelated_archived_source_comment: 'BTC-25JUN21-28000-P is a separate API formatting example and does not identify the option held in the author screenshot.',
  },
  decision_control: {
    meaning: 'Node VM executes unchanged archived JavaScript with capability-free recorded/synthetic host functions, with no network, credentials, orders, fills, P&L or statistic. March 29 screenshot feeds a single snapshot. Observation March 28 order logs have no synchronized BBO and are not reconstructed using the March 29 quote.',
    runs,
  },
  blockers: [
    'The author identified Deribit testnet and explicitly disclaimed ordinary historical backtesting of the published connector-dependent script.',
    'The two FMZ exchange object labels do not identify Deribit account or subaccount IDs.',
    'The first object reads authenticated BTC account delta_total, including price-adjusted option delta and futures BTC positions as documented today. Screenshot position delta alone cannot recover the actual full account response or 2021 hedge path.',
    'The reported March 28 hedge actions are submissions. The UTC timestamp mapping, threshold overrides, account positions, earlier option orders and cashflows, synchronized testnet quotes, hedge fills, funding, fees and exit or settlement receipts are missing.',
  ],
};
writeFileSync(join(root, 'fmz-round57-245-deribit-hedge.json'), JSON.stringify(report, null, 2) + '\n');
console.log(`Verified source, ${screenshotEvidence.length} author images, ${runs.length} isolated controls, and no historical-fill performance row.`);
