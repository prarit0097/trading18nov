'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');

process.on('uncaughtException', error => {
  fs.writeFileSync('replay1847-error.log', (error.stack || String(error)) + '\n');
  process.exitCode = 1;
});

const source = fs.readFileSync('authored1847.js', 'utf8');
assert.equal(crypto.createHash('sha256').update(source).digest('hex'), '4065b608bcce98bf89ab68c11fcf0dadd32e123facba4f02ae19cd47d2c7307c');
const depthMode = process.argv[3] === 'depth';
const inputs = JSON.parse(fs.readFileSync(depthMode ? 'inputs-depth1847.json' : 'inputs1847.json', 'utf8'));
const fee = .00059;
const ackDelay = 250_000;
const params = { OpAmount:.1, MaxSpace:.5, SlidePrice:.1, MaxAmount:.3, AddGoal:1, AddLine:.8,
  ProfitGoal:.5, Interval:1, RestoreIt:false, RestorePrice:0, RestoreAmount:0, RestoreProfit:0,
  SaveLocal:false, AutoReverse:true, MinStock:.01, OpType:0, OpMode:0, RestoreType:0 };

function run({ tape, start, end, hour }) {
  const exit = Symbol('terminal');
  let cash = 10_000, stock = .1, book, depth, last, clock = start, cursor = 0, seq = 0, exitReason, cleaning = false;
  let depthBlocker = null;
  const orders = new Map(), submitted = [], fills = [], cancels = [], profits = [], marks = [];
  const unchanged = () => Math.abs(stock - .1) < 1e-10 && orders.size === 0;
  function available() {
    let FrozenBalance = 0, FrozenStocks = 0;
    for (const o of orders.values()) {
      if (o.Type === 0) FrozenBalance += (o.Amount-o.DealAmount) * o.Price * (1+fee);
      else FrozenStocks += o.Amount-o.DealAmount;
    }
    return { Balance:cash-FrozenBalance, Stocks:stock-FrozenStocks, FrozenBalance, FrozenStocks };
  }
  function fill(o, quantity, price, proof, mode) {
    const sign = o.Type === 0 ? 1 : -1;
    const paid = quantity * price * fee;
    cash -= sign * quantity * price + paid;
    stock += sign * quantity;
    o.DealAmount += quantity;
    assert(cash >= -1e-8 && stock >= -1e-10);
    fills.push({order:o.Id, direction:sign === 1 ? 'buy' : 'sell', quantity, price, fee:paid,
      receipt:clock, proof, mode, cash, stock});
    if (o.DealAmount >= o.Amount - 1e-12) orders.delete(o.Id);
  }
  function advance(target) {
    while (cursor < tape.length && tape[cursor][0] <= target) {
      const row = tape[cursor++];
      const [at, , kind, a, b, amount, side] = row;
      clock = at;
      if (kind === 'book') { book = row; continue; }
      if (kind === 'depth') { depth = row; continue; }
      last = +b;
      let left = +amount;
      const buy = side === 'sell';
      const pending = [...orders.values()].filter(o => (o.Type === 0) === buy);
      pending.sort((a,b) => (buy ? b.Price-a.Price : a.Price-b.Price) || a.Id-b.Id);
      for (const o of pending) {
        if (left <= 1e-12) break;
        const through = buy ? +b < o.Price : +b > o.Price;
        if (through && row[1] > o.ack) {
          const part = Math.min(left, o.Amount-o.DealAmount);
          if (part > 1e-12) fill(o, part, o.Price, row, 'maker');
          left -= part;
        }
      }
    }
    clock = target;
  }
  function sweep(buy, price, quantity) {
    const side = buy ? 3 : 4;
    const touch = [+book[buy ? 4 : 3], +book[buy ? 6 : 5]];
    if (quantity <= touch[1]) return [[quantity, touch[0], book, 'taker']];
    const units = depth && depth[side].map(pair => pair.map(Number));
    if (!units || clock-depth[0] > 250_000 || touch.some((value, i) => units[0][i] !== value)) {
      return null;
    }
    let remaining = quantity;
    const receipts = [];
    for (const [level, size] of units) {
      if (buy ? level > price : level < price) return receipts;
      const fillSize = Math.min(remaining, size);
      receipts.push([fillSize, level, depth, 'taker-depth']);
      remaining -= fillSize;
      if (remaining <= 1e-12) return receipts;
    }
    return null;
  }
  function submit(type, requestedPrice, requestedSize) {
    const decision = clock;
    const ack = decision + ackDelay;
    if (ack > end) { exitReason = 'time-limit'; throw exit; }
    advance(ack);
    assert(book && ack-book[0] < 5_000_000);
    const price = (type === 0 ? Math.floor(requestedPrice*100+1e-7) : Math.ceil(requestedPrice*100-1e-7))/100;
    const quantity = Math.floor(requestedSize*1_000_000+1e-7)/1_000_000;
    const account = available();
    const funded = type === 0 ? account.Balance+1e-8 >= price*quantity*(1+fee) : account.Stocks+1e-10 >= quantity;
    const admitted = funded && quantity >= .000001 && quantity*price >= 10;
    const buy = type === 0;
    const atTouch = +book[buy ? 4 : 3];
    const crosses = buy ? price >= atTouch : price <= atTouch;
    const receipt = admitted && depthMode && crosses ? sweep(buy, price, quantity) : [];
    if (receipt === null) {
      exitReason = 'unresolved-crossing-depth';
      depthBlocker = {decision, ack, price, quantity, book, depth};
      throw exit;
    }
    const id = admitted ? ++seq : null;
    submitted.push({id, type, decision, ack, requestedPrice, requestedSize, price, quantity, book});
    if (id === null) return null;
    const o = { Id:id, Type:type, Price:price, Amount:quantity, DealAmount:0, ack };
    orders.set(id, o);
    if (crosses) {
      if (depthMode) {
        for (const row of receipt) fill(o, ...row);
      } else {
        const availableSize = +book[buy ? 6 : 5];
        const quantityAtTouch = Math.min(quantity, availableSize);
        assert(quantityAtTouch > 0);
        fill(o, quantityAtTouch, atTouch, book, 'taker');
      }
    }
    return id;
  }
  advance(start);
  const startingBook = book;
  const basis = 10000 + .1 * last;
  const exchange = {
    GetName:() => 'Binance', GetRate:() => 1,
    GetTicker:() => { assert(book && last && clock-book[0] < 5_000_000); return {Buy:+book[3], Sell:+book[4], Last:last}; },
    GetAccount:available,
    GetOrders:() => [...orders.values()].map(o => ({ ...o })),
    Buy:(p,q) => submit(0,p,q), Sell:(p,q) => submit(1,p,q),
    CancelOrder:(id) => { cancels.push({id, at:clock}); return orders.delete(id); },
  };
  const env = vm.createContext({ ...params, exchange, ORDER_TYPE_BUY:0, ORDER_TYPE_SELL:1,
    Log() {}, LogStatus() {}, SetErrorFilter() {}, EnableLogLocal() {},
    LogProfit(value, note) { profits.push({at:clock, value, note, flat:unchanged()}); },
    Sleep(ms) {
      if (cleaning) return;
      if (profits.some(p => p.flat && p.note.startsWith('平仓完成'))) { exitReason='source-flat'; throw exit; }
      const next = Math.min(end, clock + Math.round(ms * 1000));
      advance(next);
      if (book) marks.push([clock, cash + stock * +book[3] - basis]);
      if (clock >= end) { exitReason='time-limit'; throw exit; }
    },
  }, {codeGeneration:{strings:false, wasm:false}});
  vm.runInContext(source, env, {timeout:5_000});
  try { vm.runInContext('main()', env, {timeout:15_000}); }
  catch (error) {
    if (error !== exit) {
      if (typeof error !== 'string') throw error;
      exitReason = `authored-stop:${error}`;
    }
  }
  const workingAtStop = [...orders.values()];
  const reached = clock;
  cleaning = true;
  vm.runInContext('onexit()', env, {timeout:5_000});
  assert(orders.size === 0);
  return {hour, start, reached, end, exitReason, startingBook, basis, account:available(), ...(depthMode ? {depthBlocker} : {}),
    inventoryDelta:stock-.1, endingBook:book, submitted, fills, cancels, profits, marks, workingAtStop};
}

const packet = {params, fee, ackDelay, sessions:inputs.map(run)};
fs.writeFileSync(process.argv[2], JSON.stringify(packet, null, 2)+'\n');
