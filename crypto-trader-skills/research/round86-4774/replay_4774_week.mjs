import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createHash } from 'node:crypto';
import { ArrayFeed, Engine, compile, barMagnifierTimeframe } from './package/dist/index.js';

process.on('uncaughtException', error => {
  fs.writeFileSync('replay_4774_error.txt', error.stack || String(error));
  process.exitCode = 1;
});

const config = JSON.parse(fs.readFileSync('fmz4774-confirmed-week-inputs.json', 'utf8'));
const hash = x => createHash('sha256').update(x).digest('hex');
const sourceBytes = fs.readFileSync('variant-4774.pine');
assert.equal(hash(sourceBytes), 'eb12fe02fc78b80eb297d49661427f88864268482b11963c68c61c772c2957de');
const original = sourceBytes.toString('utf8').replaceAll('\r\n', '\n');
assert(original.includes('strategy.entry("Short", strategy.short, 0, stop=dn)'));
assert(original.includes('if size!=0\n    strategy.close_all()'));
const runFrame = '360';
const child = barMagnifierTimeframe(runFrame);
const interval = 6 * 3_600_000;
const quarter = 15 * 60_000;
assert(Number(child)*60_000 % quarter === 0 && interval % (Number(child)*60_000) === 0, child);
const point = ([time,open,high,low,close,volume]) => ({time,open:+open,high:+high,low:+low,close:+close,volume:+volume});
const size = Number(child)*60_000/quarter;

function grouped(points) {
  const output = [];
  for (let i=0; i<points.length; i+=size) {
    const part = points.slice(i,i+size);
    assert.equal(part.length,size);
    output.push({ time:part[0].time, open:part[0].open, high:Math.max(...part.map(x=>x.high)),
      low:Math.min(...part.map(x=>x.low)), close:part.at(-1).close, volume:part.reduce((sum,x)=>sum+x.volume,0) });
  }
  return output;
}

function boundSeries(weeks, column) {
  const weekMs = 7*24*3_600_000;
  return weeks.slice().reverse().map(x=>`time>=${x[0]+weekMs} ? ${x[column]} : `).join('')+'na';
}

const sourceAt = (policy, weeks) => {
  let text = original.replace('if longGate\n', `if time>=${config.active_from} and longGate\n`)
    .replace('if shortGate\n', `if time>=${config.active_from} and shortGate\n`)
    .replace('if size!=0\n    strategy.close_all()', 'strategy.close_all()')
    .replace(/^highm = request\.security[^\n]*/m, `highm = ${boundSeries(weeks,2)}`)
    .replace(/^lowm = request\.security[^\n]*/m, `lowm = ${boundSeries(weeks,3)}`);
  if (policy === 'no-zero-order') {
    text = text.replace(/if time[^\n]* and shortGate\n    strategy\.entry[^\n]*\n/, '');
  }
  if (policy === 'positive-short') {
    text = text.replace('strategy.entry("Short", strategy.short, 0, stop=dn)',
      'strategy.entry("Short", strategy.short, lot, stop=dn)');
  }
  return text;
};

const baseline = { initialCapital:50_000, commissionType:'percent', commissionValue:.059,
  marginLong:10, marginShort:10, useBarMagnifier:true };
const result = [];
for (const [market, input] of Object.entries(config.markets)) {
  const symbol = 'BINANCE:' + market + '.P';
  const chart = input.chart_6h.map(point);
  const lower = grouped(input.quarter_bars.map(point));
  assert.equal(chart[0].time,lower[0].time);
  assert.equal(chart.at(-1).time+interval,lower.at(-1).time+Number(child)*60_000);
  const coverage = {from:chart[0].time,to:chart.at(-1).time+interval};
  const magnifier = {targetTimeframe:child,bars:lower,
    chartIntervals:{closeTimes:chart.map(x=>x.time+interval),source:'utc-fixed'},
    coverage:{requested:coverage,covered:[coverage],gaps:[],complete:true}};
  for (const [policy, week] of [['literal-zero','thursday_utc'], ['no-zero-order','thursday_utc'],
    ['positive-short','thursday_utc'], ['positive-short','monday_utc']]) {
    const weekly = input.weekly[week];
    const source = sourceAt(policy, weekly);
    const plan = compile(source);
    assert.deepEqual(plan.diagnostics, []);
    const attempts = [];
    for (const backend of ['js','interp']) {
      const engine = new Engine(plan,new ArrayFeed(chart),{backend,strategy:baseline});
      engine.ctx.magnifierData = magnifier;
      await engine.run({symbol,timeframe:runFrame,mintick:market==='BTCUSDT'?.1:.01});
      const prices = [...engine.outputs.plots.values()].filter(p=>p.title.startsWith('Weekly'));
      assert.deepEqual(prices.map(p=>p.title),['Weekly high','Weekly low']);
      for (const [index, candle] of chart.entries()) {
        const previous = weekly.findLast(r=>r[0]+7*24*3_600_000<=candle.time);
        if (previous) assert.deepEqual(prices.map(p=>p.data[index]),[+previous[2],+previous[3]]);
      }
      const finalPlot = prices.map(p=>p.data.at(-1));
      const backtest = engine.strategy;
      assert(backtest.barMagnifier.active);
      assert.equal(backtest.barMagnifier.magnifiedBars, chart.length);
      attempts.push({finalPlot, backtest, openCount:engine.ctx.strategyBroker.openTradeCount});
    }
    assert.deepEqual(attempts[0],attempts[1]);
    const r = attempts[0];
    result.push({market,policy,week,sourceHash:hash(source),...r});
    console.log(market,policy,week,r.backtest.closedTrades.length,r.backtest.netProfit,r.finalPlot);
  }
}
fs.writeFileSync('fmz4774-thursday-receipt.json',JSON.stringify({child,baseline,result},null,2)+'\n');
