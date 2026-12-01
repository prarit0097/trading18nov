const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { runInNewContext } = require('node:vm');

const job = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const sha = (value) => createHash('sha256').update(value).digest('hex');
assert.equal(sha(job.source), job.source_sha256);
assert.equal(job.document_sha256, 'ad0bc27bd7f17da91b102207736ded174081ddccd08b749997f70094242df436');

const book = (bid, ask) => ({ Bids: [{ Price: bid, Amount: 1 }], Asks: [{ Price: ask, Amount: 1 }] });
const baselineAccount = { Balance: 15000, Stocks: 2, FrozenBalance: 0, FrozenStocks: 0 };
const testOrders = [
  { Type: 1, Amount: 0.09, DealAmount: 0.03, Price: 5980, AvgPrice: 5980 },
  { Type: 0, Amount: 0.12, DealAmount: 0.02, Price: 6001, AvgPrice: 6000 },
];

function oneLoop(name, quotes, accountOverrides = {}, huobiOpenOrders = []) {
  const stop = Symbol('end of first evaluation');
  const readCalls = [];
  const orders = [];
  const waits = [];
  let started = false;
  const market = (slot) => {
    const venue = slot === 0 ? 'Huobi' : 'OKCoin';
    const record = (method, price, amount, async) => {
      orders.push({ venue, method, price, amount, async });
      return 1;
    };
    return {
      GetName: () => venue,
      GetDepth: () => { readCalls.push([venue, 'initial depth']); return quotes[slot]; },
      GetOrders: () => { assert.equal(slot, 0); readCalls.push([venue, 'open orders']); return huobiOpenOrders; },
      Buy: (p, v) => record('Buy', p, v, false),
      Sell: (p, v) => record('Sell', p, v, false),
      Go(method, ...args) {
        if (method === 'GetAccount') {
          if (slot === 0 && started) throw stop;
          if (slot === 0) started = true;
        }
        if (method === 'Buy' || method === 'Sell') {
          record(method, ...args, true);
          return { wait() { waits.push([venue, method]); throw new Error('An order ack was consumed'); } };
        }
        assert.ok(method === 'GetAccount' || method === 'GetDepth');
        readCalls.push([venue, method]);
        return { wait() {
          waits.push([venue, method]);
          return method === 'GetDepth' ? quotes[slot] : { ...baselineAccount, ...accountOverrides[slot] };
        } };
      },
    };
  };
  try {
    runInNewContext(job.source + '\nmain();', {
      ...job.parameters, exchanges: [market(0), market(1)], Sleep() { throw stop; }, Log() {},
      Date: class extends Date { constructor() { super(1483716000000); } },
      _N: (value, digits) => Math.trunc((value + 1e-10) * 10 ** digits) / 10 ** digits,
    }, { codeGeneration: { strings: false, wasm: false }, filename: 'pinned-4807.js', timeout: 1000 });
    assert.fail('An unbounded authored loop returned');
  } catch (error) {
    if (error !== stop) throw error;
  }
  assert.equal(waits.filter((k) => ['Buy','Sell'].includes(k[1])).length, 0);
  return { name, read_calls: readCalls, captured_order_intents: orders, explicit_order_ack_reads: 0 };
}

const highHuobi = [book(6030, 6031), book(6000, 6001)];
const highOk = [book(6000, 6001), book(6030, 6031)];
const a = oneLoop('Huobi bid 29 CNY above OKCoin ask', highHuobi);
const b = oneLoop('OKCoin bid 29 CNY above Huobi ask', highOk);
const c = oneLoop('Same first spread with Huobi partial open orders and 0.12 BTC frozen on OKCoin', highHuobi,
  { 1: { FrozenStocks: 0.12 } }, testOrders);
const d = oneLoop('Same first spread but blocked by 2501 CNY frozen', highHuobi, { 1: { FrozenBalance: 2501 } });
assert.deepEqual(a.captured_order_intents, [
  { venue: 'Huobi', method: 'Sell', price: 6017, amount: 0.5, async: true },
  { venue: 'OKCoin', method: 'Buy', price: 6014, amount: 0.5, async: false },
]);
assert.deepEqual(b.captured_order_intents, [
  { venue: 'Huobi', method: 'Buy', price: 6017, amount: 0.5, async: true },
  { venue: 'OKCoin', method: 'Sell', price: 6014, amount: 0.5, async: false },
]);
assert.ok(Math.abs(c.captured_order_intents[0].amount - 0.491665) < 1e-12);
assert.ok(Math.abs(c.captured_order_intents[1].amount - 0.485) < 1e-12);
assert.equal(d.captured_order_intents.length, 0);
assert.ok(!d.read_calls.some((k) => k[1] === 'GetDepth'));

writeFileSync(process.argv[3], JSON.stringify({ source_sha256: job.source_sha256, worker_sha256: sha(readFileSync(__filename)),
  mode: 'Synthetic host/input controls for unchanged branch logic only. No execution, fill or historical performance modeled.',
  cases: [a,b,c,d] }, null, 2) + '\n');
