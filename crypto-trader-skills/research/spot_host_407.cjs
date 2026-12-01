const assert = require('node:assert/strict');

function spotHost({ books, trades, current, clock, fee, initial }) {
  const balances = initial.map(([cash, stock]) => ({ cash, stock }));
  const min = [0.0001, 0.003];
  const orders = [], fills = [], cancels = [], calls = [];
  const pending = [null, null];
  const nextPrint = [0, 0];
  const used = new Map();
  let call;

  function settle(order, trade, price, size, role, book = null) {
    assert.ok(size > 0 && size <= order.left + 1e-12);
    const wallet = balances[order.asset];
    const value = price * size;
    const commission = value * fee;
    wallet.stock += order.side * size;
    wallet.cash -= order.side * value + commission;
    assert.ok(wallet.cash >= -1e-8 && wallet.stock >= -1e-10);
    order.left = Math.max(0, order.left - size);
    fills.push({ order: order.id, time: trade?.time ?? clock(), price, size, fee: commission, role,
      print_id: trade?.id ?? null, observed_book: book });
  }

  function tick() {
    for (const [asset, tape] of trades.entries()) {
      while (nextPrint[asset] < tape.length && tape[nextPrint[asset]].time <= clock()) {
        const print = tape[nextPrint[asset]++];
        const order = pending[asset];
        if (order && order.left > 1e-10 && !print.rpi && print.time > order.time && print.side === -order.side
            && (print.price - order.price) * order.side < 0) {
          settle(order, print, order.price, Math.min(order.left, print.size), 'maker');
        }
      }
      if (pending[asset]?.left <= 1e-10) pending[asset] = null;
    }
  }

  function place(asset, side, price, quantity) {
    assert.equal(pending[asset], null);
    const wallet = balances[asset];
    const quantityAvailable = side === 1 ? wallet.cash / (price * (1 + fee)) : wallet.stock;
    const quantityRounded = Math.floor((quantity + 1e-10) * 1e6) / 1e6;
    assert.ok(call && quantityRounded + 1e-10 >= min[asset]);
    assert.ok(quantityRounded <= quantityAvailable + 1e-10);
    const row = books[asset].rows[current()];
    assert.equal(row[0], clock());
    const visiblePrice = row[side === 1 ? 4 : 2];
    const visibleSize = row[side === 1 ? 5 : 3];
    const order = { id: orders.length + 1, asset, side, time: clock(), price, requested: quantityRounded,
      left: quantityRounded, call: call.id };
    orders.push(order);
    if ((price - visiblePrice) * side >= 0) {
      const key = `${asset}/${row[1]}/${side}/${visiblePrice}`;
      const prior = used.get(key) || 0;
      const size = Math.min(order.left, Math.max(0, visibleSize - prior));
      if (size > 1e-10) {
        settle(order, null, visiblePrice, size, 'taker', row);
        used.set(key, prior + size);
      }
    }
    if (order.left > 1e-10) pending[asset] = order;
    return order.id;
  }

  const exchanges = balances.map((wallet, asset) => ({
    GetTicker() {
      const [, , bid, , ask] = books[asset].rows[current()];
      return { Buy: bid, Sell: ask, Last: (bid + ask) / 2 };
    },
    GetMinStock: () => min[asset],
    GetAccount() {
      const order = pending[asset];
      const reservedCash = order?.side === 1 ? order.left * order.price * (1 + fee) : 0;
      const reservedStock = order?.side === -1 ? order.left : 0;
      return { Balance: wallet.cash - reservedCash, Stocks: wallet.stock - reservedStock,
        FrozenBalance: reservedCash, FrozenStocks: reservedStock };
    },
    GetOrders() {
      const order = pending[asset];
      if (!order) return [];
      return [{ Id: order.id, Type: order.side === 1 ? 0 : 1, Price: order.price,
        Amount: order.requested, DealAmount: order.requested - order.left }];
    },
    CancelOrder(id) {
      assert.equal(id, pending[asset]?.id);
      cancels.push({ id, time: clock(), unfilled: pending[asset].left });
      pending[asset] = null;
      return true;
    },
    Buy: (price, quantity) => place(asset, 1, price, quantity),
    Sell: (price, quantity) => place(asset, -1, price, quantity),
  }));

  function wrap(original, indicators) {
    return (ex, amount) => {
      assert.equal(call, undefined);
      call = { id: calls.length + 1, start: clock(), asset: exchanges.indexOf(ex), amount, indicators };
      calls.push(call);
      const outcome = original(ex, amount);
      call.end = clock();
      call.outcome = outcome;
      call = undefined;
      return outcome;
    };
  }

  return { exchanges, tick, wrap, orders, fills, calls, cancels, balances };
}

module.exports = spotHost;
