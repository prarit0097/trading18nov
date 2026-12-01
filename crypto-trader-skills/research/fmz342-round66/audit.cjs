"use strict";
const fs=require("node:fs");
const vm=require("node:vm");
const assert=require("node:assert/strict");
const job=JSON.parse(fs.readFileSync("market-job.json","utf8"));
const strategy=new vm.Script(job.source);
const indicator=new vm.Script(job.ta);
const stop="Finished bounded replay sample";

function run(sample,aliasBsv) {
  const events={reads:[],requests:[],rejected:[],statuses:0,writes:[],stop_n:null};
  let leg="this_week";
  let direction="";
  let lastBars;
  let expected;
  const bsv={account_rights:.1,keep_deposit:0,profit_real:0,profit_unreal:0};
  const indexed=sample.asset.toLowerCase();
  const account={Stocks:.1,Info:{info:{[indexed]:bsv}}};
  if(aliasBsv) account.Info.info.bsv=bsv;
  const exchange={
    SetMarginLevel: lv => assert.equal(lv,10),
    GetName: () => "Futures_OKCoin",
    GetCurrency: () => sample.asset+"_USD",
    GetOrders: () => [],
    GetPosition: () => [],
    SetContractType: value => {assert.ok(sample.contracts[value]);leg=value;},
    SetDirection: value => {direction=value;},
    GetDepth: () => sample.contracts[leg].depth,
    GetRecords: (period) => {
      assert.equal(period,900);
      events.reads.push(leg);
      lastBars=sample.contracts[leg].bars;
      return lastBars;
    },
  };
  const box=vm.createContext({
    exchange, Date:class extends Date {constructor(...args){super(args.length?args[0]:sample.asof_ms);}},
    Math,
    PERIOD_M15:900,PD_LONG:0,PD_SHORT:1,
    _C:(callback,...args)=>callback(...args),
    _N:(value,digits)=>Math.trunc(value*10**digits)/10**digits,
    _G:(...args)=>{
      if(args.length===2) events.writes.push(args);
      return null;
    },
    Log:(...args)=>{
      const line=String(args[0]);
      if(line.startsWith("catch error:")&&!line.includes(stop)) events.rejected.push(line);
    },
    LogProfit:()=>{},
    LogStatus:value=>{
      events.statuses++;
      events.stop_n=[0,1,2].map((_,i)=>Number(value.split("\n").filter(line=>line.includes("N: "))[i]?.split("N: ")[1]));
    },
    Sleep:ms=>{
      assert.equal(ms,3000);
      throw new Error(stop);
    },
    $:{
      set_params:(price,qty,min,step,wait,maxWait)=>{
        for(const map of [price,qty,min,step]) assert.deepEqual(Object.keys(map),["Futures_OKCoin_BSV_USD"]);
        assert.equal(wait,3000); assert.equal(maxWait,6000);
      },
      retry_get_account:ex=>{assert.equal(ex,exchange);return account;},
      get_exchange_id:ex=>{assert.equal(ex,exchange);return ex.GetName()+"_"+ex.GetCurrency();},
      perform_limited_order:(side,ex,price,qty,closing,market,explicitDirection)=>{
        assert.equal(ex,exchange);
        assert.equal(market,"futures");
        assert.equal(closing,false);
        assert.equal(explicitDirection,direction);
        assert.equal(price,sample.contracts[leg].depth[side==="buy"?"Asks":"Bids"][0].Price);
        events.requests.push({leg,side,price,qty:Number.isFinite(qty)?qty:null,missing_deployment_size:!Number.isFinite(qty),direction});
        return 0;
      },
    },
  },{codeGeneration:{strings:false,wasm:false}});
  indicator.runInContext(box);
  box.$.get_ChinaTimeString=vm.runInContext("("+job.clock+")",box);
  strategy.runInContext(box);
  assert.throws(()=>vm.runInContext("main()",box,{timeout:1000}),(error)=>error.message===stop);
  assert.deepEqual(events.reads,["this_week","next_week","quarter"]);
  if(sample.asset!=="BSV"&&!aliasBsv){
    assert.equal(events.rejected.length,1);
    assert.match(events.rejected[0],/account_rights/);
    assert.equal(events.statuses,0);
    assert.equal(events.requests.length,0);
    assert.equal(events.writes.length,0);
  }else{
    assert.deepEqual(events.rejected,[]);
    assert.equal(events.statuses,1);
    assert.equal(events.writes.length,3);
    assert.ok(events.requests.every(e=>e.missing_deployment_size===(sample.asset!=="BSV")));
  }
  return {asset:sample.asset,asof:sample.asof,scope_alias_bsv:aliasBsv,asof_us:sample.asof_us,
    markets:Object.fromEntries(Object.entries(sample.contracts).map(([leg, data])=>[leg,data.symbol])),
    ...events};
}
const result=[];
for(const sample of job.cases){
  result.push(run(sample,false));
  if(sample.asset!=="BSV") result.push(run(sample,true));
}
fs.writeFileSync(process.argv[2],JSON.stringify(result,null,2)+"\n");
