const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { gunzipSync } = require('node:zlib');

const output = process.argv[2];
assert.match(output, /^imbalance5133-(first|repeat)\.json$/);
const read = name => fs.readFileSync(path.join(__dirname, name));
const sha = blob => createHash('sha256').update(blob).digest('hex');
process.on('uncaughtException', error => {
  fs.writeFileSync(path.join(__dirname, `${output}.error.txt`), String(error.stack || error));
  process.exitCode = 1;
});
const job = JSON.parse(read('imbalance5133-job.json'));
const market = read(job.market.file);
const template = read('fmz-public-spot-template.js');
assert.equal(sha(template), job.template_sha256);
assert.equal(sha(market), job.market.sha256);
assert.equal(sha(job.source), job.source_sha256);

const [boards, tape] = JSON.parse(gunzipSync(market));
const books = new Map(boards.map(row => [row[0], row]));
const END = job.market.end_us;
const ONE = 100_000_000, SCALE = BigInt(ONE) ** 2n;
const minAtoms = Math.round(job.account.min_quantity * ONE);
const step = Math.round(job.account.lot * ONE);
const div = BigInt(Math.round(1 / job.account.fee_rate));
const start = boards[0][0];
const openingCash = BigInt(job.account.cash) * SCALE;
const openingBase = Math.round(job.account.base * ONE);
let now = start, cash = openingCash, base = openingBase, idx = 0, lastTrade;
let frozenCash = 0n, frozenBase = 0;
const open = new Map(), depletion = new Map(), seen = new Set();
const orders = [], actions = [], fills = [], marks = [], signals = [], cycleStarts = [], cycleEnds = [], depthRead = [];
const ended = Symbol('historical cutoff');

const value = (px, q) => BigInt(px) * BigInt(q);
const cost = (px, q) => value(px, q) + value(px, q) / div;
function execute(o, px, q, at, kind, witness) {
  assert.ok(q > 0 && q <= o.left && at >= o.at);
  if (kind === 'resting') {
    if (o.side === 1) frozenCash -= cost(o.px, o.left) - cost(o.px, o.left - q);
    else frozenBase -= q;
  }
  o.left -= q;
  if (o.left === 0) open.delete(o.id);
  const amount = value(px, q), fee = amount / div;
  cash -= amount * BigInt(o.side) + fee;
  base += q * o.side;
  fills.push([o.id, o.side, at, px, q, fee, kind, witness]);
  assert.ok(cash >= frozenCash && base >= frozenBase && frozenCash >= 0 && frozenBase >= 0);
}

function advance(cut) {
  while (idx < tape.length && tape[idx][0] <= cut) {
    const point = tape[idx++];
    lastTrade = point;
    const [arrival, exchange, id, sign, p, q] = point;
    if (seen.has(id)) continue;
    seen.add(id);
    const eligible = [...open.values()].filter(o => o.side === -sign && o.at < arrival && (p - o.px) * o.side < 0);
    eligible.sort((a, b) => sign * (a.px - b.px) || a.id - b.id);
    let volume = q;
    for (const o of eligible) {
      if (!volume) break;
      const clip = Math.min(volume, o.left);
      execute(o, o.px, clip, arrival, 'resting', [exchange, id, p, q]);
      volume -= clip;
    }
  }
}

function submit(side, price, quantity) {
  const px = Math.round(price * 100) * (ONE / 100);
  const qty = Math.floor((quantity * ONE + 1e-6) / step) * step;
  assert.ok(Math.abs(px / ONE - price) < 1e-7);
  const order = { id: orders.length + 1, side, at: now, px, qty, left: qty, requested: [price, quantity] };
  orders.push(order);
  actions.push(['submit', now, order.id]);
  if (qty < minAtoms) order.rejection = 'modeled minimum';
  else if ((side === 1 && cost(px, qty) > cash - frozenCash) || (side === -1 && qty > base - frozenBase)) order.rejection = 'available balance';
  if (order.rejection) return null;
  const row = books.get(now);
  const levels = row[side === 1 ? 3 : 2];
  for (const [p, q, changed] of levels) {
    if (!order.left || (p - px) * side > 0) break;
    const key = `${side}/${p}/${changed}`;
    const used = depletion.get(key) || 0;
    const take = Math.min(order.left, q - used);
    assert.ok(take >= 0);
    if (take) {
      execute(order, p, take, now, 'crossing', [row[1], changed, q]);
      depletion.set(key, used + take);
    }
  }
  if (order.left) {
    assert.ok(levels.length < 20 || (levels.at(-1)[0] - px) * side > 0);
    if (side === 1) frozenCash += cost(px, order.left);
    else frozenBase += order.left;
    open.set(order.id, order);
  }
  return order.id;
}

const exchange = {
  GetDepth() {
    const row = books.get(now);
    depthRead.push([now, row?.[1] ?? null]);
    if (!row) return null;
    const decode = levels => levels.map(([p, q]) => ({ Price: p / ONE, Amount: q / ONE }));
    return { Bids: decode(row[2]), Asks: decode(row[3]) };
  },
  GetTicker() {
    const row = books.get(now);
    return row && lastTrade ? { Buy: row[2][0][0] / ONE, Sell: row[3][0][0] / ONE, Last: lastTrade[4] / ONE } : null;
  },
  GetAccount: () => ({ Balance: Number(cash - frozenCash) / Number(SCALE), Stocks: (base - frozenBase) / ONE,
    FrozenBalance: Number(frozenCash) / Number(SCALE), FrozenStocks: frozenBase / ONE }),
  GetMinStock: () => job.account.min_quantity,
  GetOrders: () => [...open.values()].map(o => ({ Id: o.id, Type: o.side === 1 ? 0 : 1, DealAmount: (o.qty - o.left) / ONE })),
  Buy: (p, q) => submit(1, p, q),
  Sell: (p, q) => submit(-1, p, q),
  CancelOrder(id) {
    const order = open.get(id);
    assert.ok(order);
    actions.push(['cancel', now, id, order.left]);
    if (order.side === 1) frozenCash -= cost(order.px, order.left);
    else frozenBase -= order.left;
    return open.delete(id);
  },
};
const unusedIndicator = () => assert.fail('The source did not request indicators');
const scope = {
  ...job.publisher_parameters, ...job.template_config, exchange, $: {}, ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1,
  TA: { EMA: unusedIndicator, MA: unusedIndicator }, talib: { KAMA: unusedIndicator }, MAType: 0,
  PD_LONG: 0, PD_SHORT: 1, _C: fn => fn(), _N: (x, n = 4) => Math.trunc(x * 10 ** n + Math.sign(x) * 1e-9) / 10 ** n,
  Sleep(ms) {
    assert.ok(ms === 1000 || ms === 10000);
    const row = books.get(now);
    if (row) marks.push([now, lastTrade[4], cash, base]);
    now += ms * 1000;
    advance(Math.min(now, END - 1));
    if (now >= END) throw ended;
  },
  Log(...args) {
    if (args[0] === '开仓详情') cycleStarts.push({ at: now, fill_index: fills.length, position: { ...args[1] }, base });
    if (args[0] === '止损, 持仓均价:') signals.push([now, lastTrade[4], args[1], args[3], args[5], args[7], fills.length]);
  },
  LogStatus(...args) { if (args[0] === '买量:') signals.push([now, args[1], args[3], args[5], args[7]]); },
  LogProfit(value, ...args) { cycleEnds.push({ at: now, fill_index: fills.length, cash, base, source_value: value, source_exit: args[5] }); },
};
advance(now);
const seedPrice = lastTrade[4];
try {
  vm.runInNewContext(`${template.toString()}\n${job.source}\nmain()`, scope, { timeout: 120_000, contextCodeGeneration: { strings: false, wasm: false } });
  assert.fail('Unexpected author exit');
} catch (error) { if (error !== ended) throw error; }
marks.push([END - 1, lastTrade[4], cash, base]);
const receipt = { start, end: END, openingCash, openingBase, seedPrice, marks, signals, cycleStarts, cycleEnds,
  depthRead, orders, actions, fills, terminal: { cash, base, active: [...open.keys()], frozenCash, frozenBase },
  hashes: { job: sha(read('imbalance5133-job.json')), worker: sha(read(path.basename(__filename))) } };
fs.writeFileSync(path.join(__dirname, output), JSON.stringify(receipt, (_, v) => typeof v === 'bigint' ? v.toString() : v) + '\n');
