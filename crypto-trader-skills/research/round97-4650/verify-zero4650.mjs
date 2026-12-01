import assert from "node:assert/strict";
import fs from "node:fs";
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const runtimeRoot = process.argv[2];
const { ArrayFeed, Engine, compile } = await import(pathToFileURL(join(runtimeRoot,"dist/index.js")).href);
const base = 1675209600000;
const dayMs = 86400000;
const receipts = [];
const fixed = {
  initialCapital: 50000, marginLong: 10, marginShort: 10,
  commissionType:"percent", commissionValue:0.01, pyramiding:0
};

for (const reason of ["Stop","Take"]) {
  const favorable = reason === "Take";
  const candles = [[100,101,99,100],[100,101,99,100],[100,101,99,100],
                   favorable ? [100,107,99,106] : [100,101,96,97]];
  const chart = candles.map(([open,high,low,close],i)=>({time:base+i*dayMs,open,high,low,close,volume:10000}));
  for (const zero of [0,1]) {
    const source = `//@version=6
strategy("Literal quantity control", overlay=true, default_qty_type=strategy.percent_of_equity, default_qty_value=100, pyramiding=0)
tp=input.float(5.0)
sl=input.float(2.0)
avg=strategy.position_avg_price
if bar_index==1
    strategy.entry("Long",strategy.long,qty=1)
if strategy.position_size>0
    strategy.entry("Take",strategy.short,${zero},limit=avg+((avg/100)*tp))
    strategy.entry("Stop",strategy.short,${zero},stop=avg-((avg/100)*sl))
plot(strategy.position_size,title="Position")
`;
    const plan = compile(source);
    assert.deepEqual(plan.diagnostics,[]);
    const versions=[];
    for (const backend of ["js","interp"]) {
      const engine=new Engine(plan,new ArrayFeed(chart),{backend,strategy:fixed});
      await engine.run({symbol:"BINANCE:BTCUSDT.P", timeframe:"D", mintick:0.1});
      const history=engine.strategy.closedTrades;
      const trail=[...engine.outputs.plots.values()].find(x=>x.title==="Position").data;
      assert.equal(history.length,1);
      assert.equal(engine.ctx.strategyBroker.openTradeCount,zero);
      assert.equal(trail.at(-1),zero===0?0:-1);
      assert.equal(history[0].entryPrice,100);
      assert.equal(history[0].exitPrice,favorable?105:98);
      versions.push({close:history[0],trail});
    }
    assert.deepEqual(versions[0],versions[1]);
    receipts.push({reason,opposite_entry_requested_quantity:zero,closed_count:1,terminal_qty:-zero,backend:"js and interp",...versions[0]});
  }
}
const packageJson=JSON.parse(fs.readFileSync(join(runtimeRoot,"package.json"),"utf8"));
assert.equal(packageJson.version,"0.13.0");
const moduleSha256=createHash("sha256").update(fs.readFileSync(join(runtimeRoot,"dist/index.js"))).digest("hex");
fs.writeFileSync("piner-zero4650.json",JSON.stringify({engine:packageJson.name,version:packageJson.version,moduleSha256,receipts},null,2)+"\n");
console.log(receipts.map(r=>[r.reason,r.opposite_entry_requested_quantity,r.closed_count,r.terminal_qty]));
