import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createHash } from 'node:crypto';
import { ArrayFeed, Engine, compile } from './package/dist/index.js';

process.on('uncaughtException', error => {
  fs.writeFileSync('replay4111-error.txt', `${error.stack || error}\n`);
  process.exitCode = 1;
});

const configBytes = fs.readFileSync('drexel4111-replay-inputs.json');
const config = JSON.parse(configBytes);
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const options = { initialCapital: 50000, commissionType: 'percent', commissionValue: .05,
  marginLong: 100, marginShort: 100, pyramiding: 0, processOrdersOnClose: false };
const results = [];

function condition(rows, field) {
  return rows.filter(row => row[field]).map(row => `time == ${row[0]}`).join(' or ') || 'false';
}

function createSource(rows) {
  return `//@version=6
strategy("Drexel order rules with bounded extrema")
bool buyGate = ${condition(rows, 1)}
bool sellGate = ${condition(rows, 2)}
if buyGate
    strategy.entry("Long", strategy.long, qty=1)
if sellGate
    strategy.close("Long")
if sellGate
    strategy.entry("Short", strategy.short, qty=1)
if buyGate
    strategy.close("Short")
plot(buyGate ? 1 : 0, "Long gate")
plot(sellGate ? 1 : 0, "Short gate")`;
}

for (const [market, input] of Object.entries(config.markets)) {
  const chart = input.chart.map(([time, open, high, low, close, volume]) => ({
    time, open: +open, high: +high, low: +low, close: +close, volume: +volume,
  }));
  for (const [policy, rows] of Object.entries(input.policies)) {
    const source = createSource(rows);
    const plan = compile(source);
    assert.deepEqual(plan.diagnostics, []);
    const attempts = [];
    for (const backend of ['js', 'interp']) {
      const engine = new Engine(plan, new ArrayFeed(chart), { backend, strategy: options });
      await engine.run({ symbol: `BINANCE:${market}.P`, timeframe: '240', mintick: market==='BTCUSDT' ? .1 : .01 });
      const plot = [...engine.outputs.plots.values()];
      assert.deepEqual(plot.map(x => x.title), ['Long gate', 'Short gate']);
      assert.deepEqual(plot[0].data, rows.map(x => Number(x[1])));
      assert.deepEqual(plot[1].data, rows.map(x => Number(x[2])));
      attempts.push({ backtest: engine.strategy, openCount: engine.ctx.strategyBroker.openTradeCount });
    }
    assert.deepEqual(attempts[0], attempts[1]);
    const result = attempts[0];
    console.log(market, policy, result.backtest.closedTrades.length, result.openCount, result.backtest.netProfit);
    results.push({ market, policy, sourceSha256: hash(source), ...result });
  }
}
fs.writeFileSync('drexel4111-broker-receipt.json', JSON.stringify({ inputSha256: hash(configBytes), options, results }, null, 2) + '\n');
