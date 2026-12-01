import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [sourcePath,runtime,barPath,outPath]=process.argv.slice(2);
const sha=(x)=>createHash('sha256').update(x).digest('hex');
const doc=readFileSync(sourcePath);
assert.equal(sha(doc),'f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c');
const prose=doc.toString('utf8').replace(/\r\n/g,'\n').match(/^\x60\x60\x60 pinescript\n([\s\S]*?)^\x60\x60\x60/m)[1];
const original=prose.slice(prose.indexOf('//@version=4'));
const barsRaw=readFileSync(barPath);
assert.equal(sha(barsRaw),'dba21e10be064b8db87dc2633a4c984467dbfaceb577ece86020e927cbe5eeea');
const market=JSON.parse(barsRaw);
const lib=join(runtime,'dist/index.js');
assert.equal(sha(readFileSync(lib)),'9a4699655d9f5d0ad105b14cf68b60d6fa1cc8a608ed85b11deebaccbaccbdea');
const {compile,Engine,ArrayFeed}=await import(pathToFileURL(lib).href);
const control='//@version=4\nindicator("SMA arithmetic check")\nplot(ta.sma(ohlc4,3),title="SMA")\n';
const fixed={initialCapital:50000,marginLong:10,marginShort:10,commissionType:'percent',commissionValue:0.01,pyramiding:0};
const ctx={symbol:'BINANCE:BTCUSDT.P',timeframe:'D',mintick:0.1};
const backends=['js','interp'];
const simpleDaily=market.bars.map(({open,high,low,close})=>(open+high+low+close)/4);
const expected=simpleDaily.map((_,i)=>i<2?null:(simpleDaily[i]+simpleDaily[i-1]+simpleDaily[i-2])/3);
for (const backend of backends) {
  const probe=new Engine(compile(control),new ArrayFeed(market.bars),{backend});
  await probe.run(ctx);
  const plot=[...probe.outputs.plots.values()][0].data;
  assert.equal(plot.filter(Number.isFinite).length,309);
  assert.ok(expected.every((val,i)=>val===null?!Number.isFinite(plot[i]):Math.abs(val-plot[i])<1e-8));
}
const match='ma = sma(ohlc4, 3)';
assert.equal(original.split(match).length,2);
const compatible=original.replace(match,'ma = ta.sma(ohlc4, 3)');
assert.equal(compatible.replace('ma = ta.sma(ohlc4, 3)',match),original);
function observeFirstTransition(broker) {
  const calls=[];
  for (const name of ['entry','cancel','execute']) {
    const actual=broker[name].bind(broker);
    broker[name]=(...args)=>{
      const tracked=name === 'execute' || broker.host.idx===38 || broker.host.idx===39;
      const before=broker.size;
      const result=actual(...args);
      if (tracked) calls.push({name,bar:broker.host.idx,before,after:broker.size,
        args:structuredClone(args),pending:structuredClone(broker.pending)});
      return result;
    };
  }
  return calls;
}
const receipts=[];
for (const backend of backends) {
  const strategy=new Engine(compile(compatible),new ArrayFeed(market.bars),{backend,strategy:fixed});
  const observed=observeFirstTransition(strategy.ctx.strategyBroker);
  await strategy.run(ctx);
  const plots=[...strategy.outputs.plots.values()];
  const values=plots[0].data;
  assert.ok(expected.every((val,i)=>val===null?!Number.isFinite(values[i]):Math.abs(val*.95-values[i])<1e-8));
  const actual=strategy.strategy;
  const broker=strategy.ctx.strategyBroker;
  receipts.push({observed,closedTrades:actual.closedTrades,openCount:broker.openTradeCount,
    initialCapital:broker.settings.initialCapital,marginCalls:broker.marginCallCount,
    lastPosition:broker.size,pending:broker.pending,
    plotFiniteCount:values.filter(Number.isFinite).length,
    longLimitByBar:values.map(x=>Number.isFinite(x)?x:null)});
}
assert.deepEqual(receipts[0],receipts[1]);
const result={pinnedDocumentSha256:sha(doc),originalExecutableSha256:sha(original),compatibleExecutableSha256:sha(compatible),
  backends,market:market.inputs,barsSha256:sha(barsRaw),runtimeSha256:sha(readFileSync(lib)),
  comparedSmaValues:expected.filter(Number.isFinite).length,timingAndCostOptions:fixed,engine:receipts[0]};
writeFileSync(outPath,JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({closed:result.engine.closedTrades.length,
  first:result.engine.closedTrades[0],last:result.engine.closedTrades.at(-1),
  openCount:result.engine.openCount,marginCalls:result.engine.marginCalls,terminalPosition:result.engine.lastPosition},null,2));

