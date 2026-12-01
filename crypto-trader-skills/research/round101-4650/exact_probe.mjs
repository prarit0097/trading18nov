import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [md, runtime, scratch] = process.argv.slice(2);
const sha = (payload) => createHash('sha256').update(payload).digest('hex');
const raw = readFileSync(md);
assert.equal(sha(raw), 'f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c');
const normalized = raw.toString('utf8').replace(/\r\n/g,'\n');
const proseSource = normalized.match(/^\x60\x60\x60 pinescript\n([\s\S]*?)^\x60\x60\x60/m)[1];
const archivedDigest = sha(proseSource.split('\n').map(line=>line.trimEnd()).join('\n').trim());
assert.equal(archivedDigest,'9ef8c4bcbcb5e8c309609cc083599a47c482e44d5b67a4059b2f5e5b97b5c512');
const exact = proseSource.slice(proseSource.indexOf('//@version=4'));
assert.ok(exact.includes('ma = sma(ohlc4, 3)') && exact.includes('strategy.entry("Stop", strategy.short, 0,'));

const lib = join(runtime,'dist/index.js');
const librarySha = sha(readFileSync(lib));
assert.equal(librarySha,'9a4699655d9f5d0ad105b14cf68b60d6fa1cc8a608ed85b11deebaccbaccbdea');
const pkg=JSON.parse(readFileSync(join(runtime,'package.json'),'utf8'));
assert.equal(pkg.version,'0.13.0');
const { compile, Engine, ArrayFeed } = await import(pathToFileURL(lib).href);
const market = JSON.parse(readFileSync(join(scratch,'bars.json'),'utf8'));
assert.equal(market.bars.length,311);
const fixed = {initialCapital:50000,marginLong:10,marginShort:10,commissionType:'percent',commissionValue:0.01,pyramiding:0};
const opts = {symbol:'BINANCE:BTCUSDT.P',timeframe:'D',mintick:0.1};

const results=[];
let metadataComment;
try { metadataComment = {diagnostics:compile(proseSource).diagnostics}; }
catch (err) { metadataComment = {error:err.name,message:err.message}; }
for (const backend of ['js','interp']) {
  const item={backend,stage:'compile'};
  const engine=new Engine(compile(exact), new ArrayFeed(market.bars),{backend,strategy:fixed});
  item.compile_diagnostics=compile(exact).diagnostics;
  item.stage='execute';
  try {
    await engine.run(opts);
    item.stage='complete';
    item.closedTrades=engine.strategy.closedTrades;
    item.openTradeCount=engine.ctx.strategyBroker.openTradeCount;
    item.plotFiniteCounts=[...engine.outputs.plots.values()].map(plot=>({
      title:plot.title, finite:plot.data.filter(Number.isFinite).length, candles:plot.data.length
    }));
  } catch (err) {
    item.error=err.name;
    item.message=err.message;
    item.closedTradesDuringFailedRun=engine.strategy.closedTrades.length;
    item.openTradesDuringFailedRun=engine.ctx.strategyBroker.openTradeCount;
  }
  results.push(item);
}
const aliasProbe = `//@version=4
indicator("Legacy alias diagnostic")
plot(sma(ohlc4, 3), title="bare SMA")
plot(ta.sma(ohlc4, 3), title="namespaced SMA")
plot(input(-5.0), title="input control")`;
const aliases=[];
for (const backend of ['js','interp']) {
  const probe=new Engine(compile(aliasProbe),new ArrayFeed(market.bars),{backend});
  await probe.run(opts);
  const plots=Object.fromEntries([...probe.outputs.plots.values()].map(plot=>[plot.title,plot.data.filter(Number.isFinite)]));
  assert.equal(plots['bare SMA'].length,0);
  assert.equal(plots['namespaced SMA'].length,309);
  assert.equal(plots['input control'].length,311);
  const expected=market.bars.slice(0,3).reduce((acc,m)=>acc+(m.open+m.high+m.low+m.close)/4,0)/3;
  assert.ok(Math.abs(plots['namespaced SMA'][0]-expected)<1e-8);
  aliases.push({backend,bare_sma_finite:plots['bare SMA'].length,namespaced_sma_finite:plots['namespaced SMA'].length,
    input_control_finite:plots['input control'].length,independently_computed_first_sma:expected});
}
const report={aliases,runtime:{name:pkg.name,version:pkg.version,moduleSha256:librarySha},
  pinnedMdSha256:sha(raw),archivedPineSha256:archivedDigest,executableSha256:sha(exact),
  market:market.inputs,candles:market.bars.length,first:market.bars[0].time,last:market.bars.at(-1).time,
  model:fixed,metadataComment,backends:results};
writeFileSync(join(scratch,'piner-exact-source-probe.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({metadataComment,results:results.map(x=>({...x,closedTrades:x.closedTrades?.length}))},null,2));
