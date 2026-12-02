const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dir = process.argv[2];
const document = fs.readFileSync(process.argv[3]);
const hash = raw => crypto.createHash('sha256').update(raw).digest('hex');
assert.equal(hash(document), '125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47');
const source = document.toString().match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
const historical = JSON.parse(fs.readFileSync(path.join(dir,'historical-input.json')));
const roles = ['this_week','next_week','quarter'];
const address = 'Futures_OKCoin_BTC_USD';
const script = new vm.Script(`${source}\nObject.assign(price_n,{${address}:1}); Object.assign(num_n,{${address}:1}); Object.assign(minestbuy,{${address}:0.1}); Object.assign(price_step,{${address}:0.1}); Object.assign(contract_min,{${address}:100}); ok_future_target='btc'; main();`, { filename:'pinned-fmz-643.js' });
const stop = Symbol('end of tape');

function run({ticks, bars, control, seededPositions=[]}) {
  let tick = 0, lane;
  const calls = [], stats = {status:0, records:[0,0,0], depths:[0,0,0], ma:0, waits:0, helperSetup:0, orderIntent:0, authoredAlerts:0};
  const laneOf = name => { const i=roles.indexOf(name); assert.ok(i>=0); return i; };
  const positions = seededPositions.slice();
  const exchange={
    SetMarginLevel(level) { assert.equal(level, 10); },
    SetContractType(name) { lane=laneOf(name); },
    GetName:()=> 'Futures_OKCoin', GetCurrency:()=> 'BTC_USD',
    GetOrders:()=>[],
    GetDepth(){ stats.depths[lane]++; const [bid,ask] = ticks[tick][1][lane]; return { Bids:[{Price:bid}],Asks:[{Price:ask}] }; },
    GetRecords(period){ assert.equal(period,3600); const index=ticks[tick][2]; assert.ok(index>=51); stats.records[lane]++; return bars[lane].slice(index-51,index); },
    GetPosition:()=> positions,
    SetDirection(dir){ assert.ok(control); calls.push({method:'SetDirection',dir,role:roles[lane]}); },
  };
  const $={
    set_params(p,n,minimum,increment,wait,maxWait) {
      assert.equal(p[address],1); assert.equal(n[address],1); assert.equal(minimum[address],.1); assert.equal(increment[address],.1);
      assert.equal(wait,3000);assert.equal(maxWait,10000);stats.helperSetup++;
    },
    retry_get_account(ex){ assert.equal(ex,exchange); return {Stocks:1,Info:{info:{btc:{account_rights:1,keep_deposit:0,profit_real:0,profit_unreal:0,risk_rate:100}}}}; },
    get_exchange_id(ex){ assert.equal(ex,exchange); return address; },
    get_ChinaTimeString:()=> new Date(ticks[tick][0]+8*3600000).toISOString(),
    perform_limited_order(side,ex,price,quantity,force,type,direction){
      stats.orderIntent++; assert.ok(control,'historical order branch would require original helper');
      assert.equal(ex,exchange); assert.equal(type,'futures');
      calls.push({method:'perform_limited_order',role:roles[lane],side,price,quantity,force,direction});
      return quantity;
    },
  };
  const TA={ MA(records,length){ stats.ma++; assert.equal(records.length,51); assert.equal(length,30); return [records.slice(-length).reduce((sum,bar)=>sum+bar.Close,0)/length]; } };
  const context={ exchange,$,TA,PERIOD_H1:3600,PD_LONG:0,PD_SHORT:1,_C:(fn,...args)=>fn(...args),
    Log(message){ if (message.includes('套利机会')) stats.authoredAlerts++; }, LogProfit(amount){ assert.equal(amount,1); },
    LogStatus(value){ assert.ok(!value.includes('NaN')); stats.status++; },
    Sleep(ms){ assert.equal(ms,3000); stats.waits++; if (++tick >= ticks.length) throw stop; },
  };
  try { script.runInNewContext(context,{timeout:15000,contextCodeGeneration:{strings:false,wasm:false}}); assert.fail('expected bounded end'); }
  catch (error) { if (error !== stop) throw error; }
  assert.equal(stats.status,ticks.length); assert.equal(stats.waits,ticks.length);
  assert.equal(stats.helperSetup,1);
  assert.deepEqual(stats.records,[ticks.length,ticks.length,ticks.length]);
  assert.deepEqual(stats.depths,stats.records);
  assert.equal(stats.ma,ticks.length*3);
  return {stats,calls};
}

const actual=run(historical);
assert.equal(actual.stats.orderIntent,0);
assert.equal(actual.stats.authoredAlerts,0);
const bars=Array.from({length:3},()=>Array.from({length:51},()=>({Close:100})));
const one=(books, args={})=> run({ticks:[[historical.ticks[0][0],books,51]],bars,control:true,...args});
const entry=one([[99,100],[103,104],[99,100]]);
assert.deepEqual(entry.calls.filter(x=>x.method==='perform_limited_order').map(x=>[x.role,x.direction,x.price,x.quantity,x.force]),[
  ['this_week','buy',100,100,false],['next_week','sell',103,100,true]
]);
const exit=one([[100,100.1],[100,100.1],[100,100.1]],{seededPositions:[
  {ContractType:'this_week',Type:0,Amount:100,Price:100},
  {ContractType:'next_week',Type:1,Amount:100,Price:103},
]});
assert.deepEqual(exit.calls.filter(x=>x.method==='perform_limited_order').map(x=>[x.role,x.direction,x.price,x.quantity,x.force]),[
  ['this_week','closebuy',100,100,false],['next_week','closesell',100.1,100,true]
]);
const proof={source_sha256:hash(source),document_sha256:hash(document),parameter_scope:'BTC symbol/venue keys and inverse contract face/tick/min settings only. Original source text retained.',market:actual,branch_controls:{entry,exit}};
fs.writeFileSync(path.join(dir,'native-proof.json'),JSON.stringify(proof,null,2)+'\n');
console.log(JSON.stringify(proof));
