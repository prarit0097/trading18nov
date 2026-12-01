'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const zlib = require('node:zlib');

const [directory, day, preloadArg, output] = process.argv.slice(2);
const preload = Number(preloadArg);
assert.ok(preload === 1000 || preload === 200);
const load = (file) => fs.readFileSync(path.join(directory, file));
const input = JSON.parse(zlib.gunzipSync(load(`${day}-replay-input-extended.json.gz`)));
const config = JSON.parse(load('author-parameters.json'));
const source = load('authored.js');
assert.equal(require('node:crypto').createHash('sha256').update(source).digest('hex'), config.source_sha256);
const { start, end, step, history, steps, liquidation_messages: messages } = input;
const initialWallet = 1;
const feeRate = 0.00075;
let now = start;
let market = steps[0];
let side = null;
let controls = { margin: null, contract: null, delay: null };
let position = { signed: 0, entryValue: 0, entryFee: 0 };
let cash = initialWallet;
let lastMessage = null;
let cursor = 0;
let dropped = 0;
let maxQueue = 0;
let queue = [];
let positionSeen = null;
let maximumSize = 0;
let minimumFreeMargin = initialWallet;
let bars = history.slice(-preload).map(asBar);
let plotBars = [];
let sleep = new Map();
let equityPeak = initialWallet;
let markedDrawdown = 0;
let lastEquity = initialWallet;
const halted = {};
const consumed = new Map();
const fills = [];
const closed = [];
const polls = [];
const reads = [];

function asBar([time, Open, High, Low, Close, Volume]) {
  return { Time: time / 1e3, Open, High, Low, Close, Volume };
}

function setBar(row) {
  if (!row) return;
  const bar = asBar(row);
  if (bar.Time === bars.at(-1).Time) bars[bars.length - 1] = bar;
  else if (bar.Time === bars.at(-2).Time) bars[bars.length - 2] = bar;
  else if (bar.Time > bars.at(-1).Time) bars.push(bar);
}

function refresh() {
  const index = (now - start) / step;
  assert.ok(Number.isInteger(index) && market[0] <= now);
  market = steps[index];
  assert.equal(market[0], now);
  setBar(market[2]);
  setBar(market[1]);
  const visible = market[3] ?? [bars.at(-1).Close, bars.at(-1).Time * 1e3, bars.at(-1).Time * 1e3];
  assert.ok(Math.max(...visible.slice(1)) <= now);
  const groups = new Map();
  for (const bar of bars) {
    const time = Math.floor(bar.Time / 300000) * 300000;
    if (!groups.has(time)) {
      groups.set(time, { ...bar, Time: time });
      continue;
    }
    const entry = groups.get(time);
    entry.High = Math.max(entry.High, bar.High);
    entry.Low = Math.min(entry.Low, bar.Low);
    entry.Close = bar.Close;
    entry.Volume += bar.Volume;
  }
  plotBars = Array.from(groups.values());
  return visible[0];
}

function mark() {
  const value = market[4];
  assert.ok(value || position.signed === 0);
  assert.ok(!value || Math.max(...value.slice(1)) <= now);
  const unrealized = position.signed === 0 ? 0
    : Math.sign(position.signed) * (position.entryValue - Math.abs(position.signed) / value[0]);
  lastEquity = cash + unrealized;
  equityPeak = Math.max(equityPeak, lastEquity);
  markedDrawdown = Math.max(markedDrawdown, equityPeak - lastEquity);
  const margin = position.entryValue * (1 / controls.margin + 2 * feeRate);
  minimumFreeMargin = Math.min(minimumFreeMargin, lastEquity - margin);
  return { value, unrealized };
}

function marketFill(price, quantity, description) {
  assert.equal(price, -1);
  assert.ok(['buy', 'sell'].includes(side));
  assert.ok(Number.isInteger(quantity) && quantity > 0);
  assert.ok(positionSeen);
  const purpose = description.includes('止损') ? 'stop' : description.includes('止赢') ? 'trailing' : 'entry';
  if (purpose !== 'entry') {
    assert.equal(quantity, Math.abs(positionSeen.signed));
    assert.ok(quantity <= Math.abs(position.signed));
    assert.notEqual(side === 'buy' ? 1 : -1, Math.sign(position.signed));
  } else {
    assert.ok(lastMessage && quantity === 1);
  }
  const row = market[6];
  assert.ok(row && row[0] <= now && now - row[0] <= 1e6, `stale or missing live book at ${now}`);
  const levels = row[side === 'buy' ? 3 : 2];
  let left = quantity;
  let closedGross = 0;
  let closedFees = 0;
  let closeSize = 0;
  const executions = [];
  const sign = side === 'buy' ? 1 : -1;
  for (const [askOrBid, available, revision, arrived, exchangeTime] of levels) {
    assert.ok(Math.max(arrived, exchangeTime) <= now);
    const amount = Math.min(left, available - (consumed.get(revision) ?? 0));
    if (!amount) continue;
    consumed.set(revision, (consumed.get(revision) ?? 0) + amount);
    const fee = amount / askOrBid * feeRate;
    const opposite = position.signed !== 0 && Math.sign(position.signed) !== sign;
    const closing = opposite ? Math.min(Math.abs(position.signed), amount) : 0;
    const opening = amount - closing;
    if (closing) {
      const fraction = closing / Math.abs(position.signed);
      const releasedValue = position.entryValue * fraction;
      const gross = Math.sign(position.signed) * (releasedValue - closing / askOrBid);
      closedGross += gross;
      closedFees += position.entryFee * fraction + fee * closing / amount;
      closeSize += closing;
      cash += gross;
      position.entryValue -= releasedValue;
      position.entryFee *= 1 - fraction;
    }
    if (opening) {
      position.entryValue += opening / askOrBid;
      position.entryFee += fee * opening / amount;
    }
    position.signed += sign * amount;
    cash -= fee;
    left -= amount;
    executions.push({ price: askOrBid, amount, revision, arrived, exchange: exchangeTime, fee, closing });
    if (!(left > 0)) break;
  }
  assert.equal(left, 0, `unproven complete market fill at ${now}`);
  assert.ok(position.entryValue >= 0 && (position.signed !== 0 || position.entryValue === 0));
  const orderId = fills.length + 1;
  if (closeSize) closed.push({ orderId, size: closeSize, gross: closedGross, fees: closedFees, net: closedGross - closedFees });
  fills.push({ orderId, time: now, reason: purpose, side, quantity, executions, held: position.signed,
    quotes: market[5], bookTime: row[0], sourceMessage: purpose === 'entry' ? lastMessage : null,
    sourceLast: host.ticker.Last, sourceVWAP: host.vwap, closedGross, closedFees });
  maximumSize = Math.max(maximumSize, Math.abs(position.signed));
  mark();
  assert.ok(minimumFreeMargin > 0);
  return orderId;
}

function advance() {
  while (cursor < messages.length) {
    const row = messages[cursor];
    if (row[0] > now || (row[0] === now && row[1] > 0)) break;
    queue.push(cursor++);
    if (queue.length > 4096) {
      queue.shift();
      dropped++;
    }
  }
  maxQueue = Math.max(maxQueue, queue.length);
  lastMessage = queue.length ? queue.shift() : null;
  if (lastMessage === null) return null;
  const raw = messages[lastMessage];
  const doc = JSON.parse(raw[2]);
  const event = doc.data?.[0];
  reads.push([now, lastMessage, doc.action, doc.data?.length, event?.symbol, event?.side, event?.leavesQty]);
  return raw[2];
}

function ema(values, span) {
  const output = Array(values.length).fill(NaN);
  const start = values.findIndex(Number.isFinite);
  if (start < 0 || start + span > values.length) return output;
  let seed = values.slice(start, start + span).reduce((total, value) => total + value) / span;
  output[start + span - 1] = seed;
  for (let index = start + span; index < values.length; index++) {
    seed += (values[index] - seed) * 2 / (span + 1);
    output[index] = seed;
  }
  return output;
}

function atr(records, period) {
  const out = Array(records.length).fill(NaN);
  const ranges = records.map((row, i) => i ? Math.max(row.High - row.Low,
    Math.abs(row.High - records[i - 1].Close), Math.abs(row.Low - records[i - 1].Close)) : NaN);
  let current = ranges.slice(1, period + 1).reduce((x, y) => x + y) / period;
  out[period] = current;
  for (let i = period + 1; i < ranges.length; i++) out[i] = current = (current * (period - 1) + ranges[i]) / period;
  return out;
}

class VirtualDate extends Date {
  constructor(...args) { super(...(args.length ? args : [now / 1e3])); }
  static now() { return now / 1e3; }
}

const nothing = () => undefined;
const host = vm.createContext({ ...config.defaults, PERIOD_M1: 60, PERIOD_M5: 300,
  PD_LONG: 1, PD_SHORT: 2,
  Date: VirtualDate, Log: nothing, LogStatus: nothing, LogProfit: nothing, _D: nothing,
  _C: (callback, ...args) => callback(...args), _CDelay: (ms) => { controls.delay = ms; },
  _N: (value, places) => Number(value.toFixed(places)),
  $: { PlotFlag: nothing, PlotLine: nothing, PlotRecords: nothing }, TA: { ATR: atr, EMA: ema },
  Dial: (url, ms) => {
    assert.equal(ms, 3800);
    assert.equal(url, 'wss://www.bitmex.com/realtime|reconnect=true&payload={"op":"subscribe","args":"liquidation"}');
    return { write: (frame) => assert.equal(frame, '{"op": "subscribe", "args": "liquidation"}'), read: (code) => {
      assert.equal(code, -1);
      return advance();
    } };
  },
  Sleep: (ms) => {
    assert.ok(ms === 600 || ms === 3600000);
    const record = [now, host.vwap, host.ticker.Last, position.signed, lastEquity, lastMessage];
    polls.push(record);
    sleep.set(ms, (sleep.get(ms) ?? 0) + 1);
    now = Math.min(now + ms * 1e3, end);
    if (now >= end) throw halted;
    refresh();
  },
  exchange: {
    SetMarginLevel: (newMargin) => { controls.margin = newMargin; },
    SetContractType: (contract) => { controls.contract = contract; },
    SetDirection: (direction) => { side = direction; },
    GetAccount: () => {
      const marked = mark();
      positionSeen = { ...position };
      return { Info: { result: [{ size: Math.abs(position.signed), side: position.signed > 0 ? 'Buy'
        : position.signed < 0 ? 'Sell' : 'None', entry_price: position.signed ? Math.abs(position.signed) / position.entryValue : 0,
      leverage: controls.margin, wallet_balance: cash, unrealised_pnl: marked.unrealized, liq_price: 0 }] } };
    },
    GetRecords: (period) => {
      assert.ok(period === 60 || period === 300);
      return period === 60 ? bars.slice() : plotBars.slice();
    },
    GetTicker: () => ({ Last: market[3]?.[0] ?? bars.at(-1).Close }),
    Buy: (price, quantity, desc) => { assert.equal(side, 'buy'); return marketFill(price, quantity, desc); },
    Sell: (price, quantity, desc) => { assert.equal(side, 'sell'); return marketFill(price, quantity, desc); },
  },
});
refresh();
try {
  vm.runInContext(`${source.toString()}\nmain();`, host, { filename: 'authored.js', timeout: 165000 });
  assert.fail('source returned without finishing replay');
} catch (error) {
  if (error !== halted) throw error;
}
assert.deepEqual(controls, { margin: 3, contract: 'swap', delay: 100 });
refresh();
mark();
const gross = closed.reduce((n, row) => n + row.gross, 0);
const fees = closed.reduce((n, row) => n + row.fees, 0);
let closedPeak = 0;
let running = 0;
let closedDrawdown = 0;
for (const row of closed) {
  running += row.net;
  closedPeak = Math.max(closedPeak, running);
  closedDrawdown = Math.max(closedDrawdown, closedPeak - running);
}
const summary = { day, preload, start, end, controls, messagesObserved: messages.length, messagesRead: cursor - queue.length,
  maxQueue, dropped, sleep: Object.fromEntries(sleep), maximumSize, minimumFreeMargin, fills: fills.length,
  closed: closed.length, netWins: closed.filter((row) => row.net > 0).length, gross, fees, net: gross - fees,
  closedDrawdown, markedDrawdown, endWallet: cash, endMarkedEquity: lastEquity, endingPosition: position.signed,
  endingEntryValue: position.entryValue, endingEntryFee: position.entryFee };
fs.writeFileSync(output, zlib.gzipSync(JSON.stringify({ summary, fills, closed, polls, reads }), { level: 9 }));
console.log(JSON.stringify(summary));
