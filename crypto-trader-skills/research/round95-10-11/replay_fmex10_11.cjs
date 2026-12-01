"use strict";

const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");

const input = JSON.parse(fs.readFileSync("fixtures10-11.json","utf8"));
const hash = data => createHash("sha256").update(data).digest("hex");
const done = Symbol("end of archived quote clip");
const instrument = "BTCUSD_P";

function runtime(id, rows, positions) {
  const script = fs.readFileSync(String(id) + "-exact.js","utf8");
  assert.equal(hash(script), input.docs[id].source_sha256);
  const config = input.docs[id].settings;
  let current = 0;
  let ms = 1700000000000;
  let after = false;
  const calls = [];
  const push = (op, args = {}) => calls.push({op, sample: current + 1, synthetic_elapsed_ms: ms - 1700000000000, onexit: after, ...args});
  const noop = () => true;
  const exchange = {
    GetName: () => "Futures_FMex",
    GetLabel: () => "FMEX offline candidate",
    GetAccount: noop,
    GetDepth: noop,
    GetTicker: noop,
    GetRecords: noop,
    GetTrades: noop,
    GetOrders: noop,
    SetContractType: noop,
    IO(mode, method, route, body) {
      if (mode === "base") {
        assert.equal(method, "https://api.fmex.com");
        push("configured_public_base");
        return true;
      }
      if (mode === "extend") {
        assert(Object.keys(JSON.parse(method))[0].includes("/v3/contracts/orders"));
        push("configured_order_params");
        return true;
      }
      assert.equal(mode, "api");
      assert.equal(method, route.startsWith("/v2") || route.includes("/positions") ? "GET" : "POST");
      if (route === "/v2/market/ticker/BTCUSD_P") {
        push("observed_FMEX_ticker");
        return {data:{ticker:rows[current].map(Number)}};
      }
      if (route === "/v3/broker/auth/contracts/positions") {
        push("modeled_positions_fixture");
        return {data:{results:positions}};
      }
      if (route === "/v3/contracts/orders/cancel") {
        push("cancel_all_intent");
        return {data:{id:"stub_cancellation_intent"}};
      }
      if (route === "/v3/contracts/orders") {
        const args = new URLSearchParams(body);
        const type = args.get("type");
        const direction = args.get("direction");
        const quantity = Number(args.get("quantity"));
        const price = args.has("price") ? Number(args.get("price")) : null;
        assert.equal(args.get("symbol"), instrument);
        assert(["LONG","SHORT"].includes(direction));
        assert(Number.isInteger(quantity) && quantity > 0);
        assert(type==="LIMIT" ? price>0 && args.get("post_only")==="true" : type==="MARKET" && price===null);
        push("order_intent",{type,direction,quantity,price,post_only:args.get("post_only")==="true"});
        return {data:{id:"stub_order_intent_only"}};
      }
      throw new Error("Unexpected FMEX method in offline fixture");
    }
  };
  function SimDate() {
    return new Date(ms);
  }
  const context = vm.createContext({
    ...config, exchange, exchanges:[exchange],
    Date:SimDate, _C:(f,...args)=>f(...args), _CDelay:noop, _:{each:(a,f)=>a.forEach(f)},
    Log:noop, SetErrorFilter:noop,
    Sleep(delay) {
      push("sleep",{delay});
      ms += delay;
      if (delay===config.Interval*1000) {
        if (current+1===rows.length) throw done;
        current++;
      } else assert.equal(delay,60000);
    },
  }, {codeGeneration:{strings:false,wasm:false}});
  new vm.Script(script,{filename:String(id)+"-exact.js"}).runInContext(context,{timeout:1400});
  vm.runInContext("init()",context,{timeout:1000});
  assert.throws(() => vm.runInContext("main()",context,{timeout:1600}), error => error===done);
  after=true;
  vm.runInContext("onexit()",context,{timeout:1000});
  assert.equal(calls.filter(c => c.onexit).length,1);
  assert.equal(calls.at(-1).op,"cancel_all_intent");
  return calls;
}
const positions = (symbol,direction,quantity) => [{symbol,direction,quantity}];

function observed() {
  const work = {};
  for (const id of [10,11]) {
    const config=input.docs[id].settings;
    const seed=id===10 ? "SHORT" : "LONG";
    const authoredNearCount=id===10 ? 10 : 8;
    const details=[];
    for (const [i,raw] of input.sessions.entries()) {
      const q=raw.map(t=>t.map(Number));
      const normal=runtime(id,q,positions(instrument,seed,100));
      const flat=runtime(id,q,[]);
      const n=normal.filter(k=>k.op==="order_intent");
      const f=flat.filter(k=>k.op==="order_intent");
      assert(n.every(k=>k.type==="LIMIT"));
      assert(f.every(k=>k.type==="LIMIT"));

      for (const [offset,ticker] of q.entries()) {
        const ratio=id===10 ? 2 : 3;
        const bid=ticker[3]>40000 && ticker[3]>ticker[5]*ratio;
        const ask=ticker[5]>40000 && ticker[5]>ticker[3]*ratio;
        const expectedElephant=bid ? (id===10 ? 6 : 9) : ask ? (id===10 ? 6 : 7) : 0;
        const normalOrders=n.filter(k=>k.sample===offset+1);
        const flatOrders=f.filter(k=>k.sample===offset+1);
        assert.equal(flatOrders.length,expectedElephant);
        assert.equal(normalOrders.length,authoredNearCount+expectedElephant);
        assert(flatOrders.every(k=>k.quantity===config.sp_perAmount*3));
        assert(normalOrders.every(k=>k.direction==="LONG"?k.price<ticker[2]:k.price>ticker[4]));
      }
      assert.equal(normal.filter(k=>k.op==="cancel_all_intent").length,1+rowsLength(q));
      assert.equal(flat.filter(k=>k.op==="modeled_positions_fixture").length,2*rowsLength(q));
      details.push({clip:i+1,records:q.length,normal_seed:{side:seed,qty_fixture_usd_face:100},
                    seeded_order_intents:n,flat_order_intents:f,first_order:normal[2].op,
                    all_source_cancellations:normal.filter(k=>k.op==="cancel_all_intent").length});
    }
    const q=input.sessions[0][0].map(Number);
    const fakeLow=[8999,1,8998.5,2,8999.5,4,0,0,0,0,0];
    const outer=runtime(id,[fakeLow],positions(instrument,seed,(seed==="SHORT" ? config.g_maxHoldingShort : config.g_maxHoldingLong)+1));
    assert.deepEqual(outer.filter(x=>x.op==="sleep").map(x=>x.delay),[60000,3000]);
    const forced=outer.filter(x=>x.op==="order_intent");
    assert.equal(forced.length,1);
    assert.equal(forced[0].direction,seed==="SHORT"?"LONG":"SHORT");
    assert.equal(forced[0].quantity,id===10?1200:800);
    assert.equal(forced[0].type,"MARKET");
    const nonTarget=runtime(id,[q],positions("UNRELATED_FMEX_CONTRACT",seed,100));
    assert.equal(nonTarget.filter(k=>k.op==="order_intent").length,authoredNearCount+ (id===10?6:9));
    work[id]={observed_market_inputs:details,
              source_boundary_control_separate_hypothetical_data:{
                  below_configured_min_with_oversize_position:forced[0],
                  hypothetical_unrelated_position_also_activates_near_quotes:true,
                  market_reduction_even_when_normal_placing_paused:true}};
  }
  return work;
}
function rowsLength(d){return d.length;}
try { fs.writeFileSync("runtime10-11.json",JSON.stringify(observed(),null,2)+"\n","utf8"); } catch(e) { fs.writeFileSync("diagnose10-11.txt",String(e.stack),"utf8"); process.exitCode=1; }
