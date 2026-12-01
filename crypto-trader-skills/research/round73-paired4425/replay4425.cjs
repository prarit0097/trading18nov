'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');

const data = JSON.parse(fs.readFileSync('scope4425.json', 'utf8'));
const source = fs.readFileSync('source4425.js', 'utf8');
assert.equal(crypto.createHash('sha256').update(source).digest('hex'), data.script_sha256);

function run(inputs) {
  const calls = [];
  const exchanges = ['wallet0', 'wallet1'].map(label => ({
    GetLabel: () => label,
    IO: (...args) => { assert.equal(args[0], 'currency'); calls.push([label, 'pair', args[1]]); },
    SetContractType: type => calls.push([label, 'contract', type]),
    SetMarginLevel: value => calls.push([label, 'leverage', value]),
    SetDirection: side => calls.push([label, 'direction', side]),
    Buy: (price, amount, symbol) => { calls.push([label, 'buy', price, amount, symbol]); return 1; },
    Sell: (price, amount, symbol) => { calls.push([label, 'sell', price, amount, symbol]); return 2; },
  }));
  const context = vm.createContext({
    exchanges,
    ...data.defaults,
    HttpQuery: (url) => {
      assert.equal(url, 'https://fapi.binance.com/fapi/v1/exchangeInfo');
      return JSON.stringify({ symbols: inputs.filters });
    },
    _N: (value, decimals) => Math.trunc(value * 10 ** decimals) / 10 ** decimals,
    _D: () => 'offline',
    Log: () => undefined,
  }, { codeGeneration: { strings: false, wasm: false } });
  vm.runInContext(source, context, { timeout: 1000 });
  vm.runInContext('getExchangeInfo()', context, { timeout: 1000 });
  const metrics = { ...context.trade_info.BTC };
  Object.assign(context.trade_info.BTC, data.initial_quote);
  const wallet = (i) => ({ USDT: { total_balance: inputs.wallet[i] }, BTC: {
    amount: inputs.positions[i], markPrice: inputs.mark[i],
    liquidationPrice: inputs.liquidations[i], hold_price: inputs.prices[i],
  } });
  Object.assign(context.assets, { wallet0: wallet(0), wallet1: wallet(1) });
  context.Trade_ex = inputs.current_long;
  // Simulate only the host dependencies needed by onTick. Preserve the authored
  // decisions, retries, stop construction, market selectors and branch order.
  context.changeMarginTypeToCROSSED = (value, symbol, exchange) =>
    calls.push([exchange.GetLabel(), 'cross', value, symbol]);
  context.cancelAll = (symbol, exchange) => calls.push([exchange.GetLabel(), 'cancel', symbol]);
  context.closeAll = (symbol, exchange) => calls.push([exchange.GetLabel(), 'flatten', symbol]);
  context.waitOrder = (id, exchange) => ({
    orderId: id, status: 'FILLED', origQty: data.quantity, executedQty: data.quantity,
    avgPrice: inputs.prices[exchange.GetLabel() === 'wallet0' ? 0 : 1],
  });
  context.updateAccount = (exchange) => {
    const btc = context.assets[exchange.GetLabel()].BTC;
    btc.amount = exchange.GetLabel() === 'wallet0' ? data.quantity : -data.quantity;
  };
  context.makeOrder = (order, exchange) => {
    const request = JSON.parse(JSON.stringify(order[0]));
    calls.push([exchange.GetLabel(), 'protect', request]);
    return { orderId: 10, status: 'NEW', price: request.price };
  };
  context.onexit = () => calls.push(['campaign', 'exit']);
  let halt = null;
  try { vm.runInContext('onTick()', context, { timeout: 1000 }); }
  catch (error) { assert.match(String(error), /^1317 /); halt = 'orphan-close'; }
  return { metrics, calls, halt };
}
const filters = (symbol, tickSize, stepSize, minQty) => ({
  baseAsset: 'BTC', symbol, filters: [{ tickSize }, { stepSize, minQty }],
});
const native = filters('BTCUSDT', '0.01', '0.001', '0.001');
const later = filters('BTCUSDC', '0.1', '0.001', '0.010');
const scenario = {
  filters: [native], wallet: [5, 8], positions: [0, 0],
  current_long: 0, mark: [data.first_mark, data.first_mark],
  liquidations: data.opening_liquidation_prices, prices: data.entry_prices,
};
const opening = run(scenario);
const orders = opening.calls.filter(x => ['buy', 'sell', 'protect'].includes(x[1]));
assert.deepEqual(orders.slice(0, 2), [
  ['wallet0', 'buy', -1, data.quantity, 'BTC'],
  ['wallet1', 'sell', -1, data.quantity, 'BTC'],
]);
assert.deepEqual(orders.filter(x => x[1] === 'protect').map(x => [x[2].workingType, x[2].reduceOnly]), [
  ['MARK_PRICE', true], ['MARK_PRICE', true],
]);
const fallback = run({
  ...scenario, positions: [data.quantity, -data.quantity],
  mark: [data.trigger.mark_price, data.trigger.mark_price],
  liquidations: data.trigger.liquidation_prices,
});
assert.deepEqual(fallback.calls, [
  ['wallet0','cancel','BTC'], ['wallet1','cancel','BTC'],
  ['wallet0','flatten','BTC'], ['wallet1','flatten','BTC'],
]);
const orphan = run({ ...scenario, positions: [0, -data.quantity] });
assert.equal(orphan.halt, 'orphan-close');
assert.equal(orphan.calls.filter(x => x[1] === 'flatten')[0][0], 'wallet1');
const collision = run({ ...scenario, filters: [native, later] });
assert.deepEqual(collision.metrics, { minQty: 0.01, priceSize: 1, amountSize: 3 });
const stopped = { opening, fallback, orphan, hypothetical_second_market_overwrites_filters: collision.metrics };
fs.writeFileSync(process.argv[2], JSON.stringify(stopped, null, 2) + '\n');
