const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');

const root = process.argv[2] || '.';
const raw = fs.readFileSync(path.join(root,'643.md'));
const hash = input => crypto.createHash('sha256').update(input).digest('hex');
assert.equal(hash(raw),'125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47');
const source = raw.toString('utf8').match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal([...source.matchAll(/\bf_orders\b/g)].length,2);
const program = new vm.Script(source+'\nmain();',{filename:'pinned-fmz-643.js'});
const roles = ['this_week','next_week','quarter'];
const stop = Symbol('bounded end of diagnostic');
const depth = (bid, ask, bidAmount=100, askAmount=100) => ({Bids:[{Price:bid,Amount:bidAmount}],Asks:[{Price:ask,Amount:askAmount}]});
const openRiskBooks = [depth(99.9,100),depth(103,103.1),depth(100,100.1)];
const flatBooks = [depth(99.9,100),depth(100,100.1),depth(100,100.1)];

function run({asset='BSV', frames, helper='fixture', failRole, updateOnOpen=false}) {
  let loop = 0;
  let activeRole;
  let direction;
  let retainedLong = 0;
  let issue = null;
  const events = [];
  const orders = [];
  const on = (name,values={}) => {events.push({loop,name,...values});};
  const env = {
    PD_LONG:0,PD_SHORT:1,PERIOD_H1:3600,
    Log(){},LogProfit(){},LogStatus(){},
    _C(method,...args){return method(...args);},
    // Flat 30-close means only isolate the source branch. It is not a market-derived MA.
    TA:{MA(records, length){assert.equal(length,30);return [records[0].Close];}},
    Sleep(ms){on('sleep',{ms,retainedLong});loop++;if(loop===frames.length)throw stop;},
    exchange:{
      SetMarginLevel(amount){on('set leverage',{amount});},
      GetName(){return 'Futures_OKCoin';},
      GetCurrency(){return `${asset}_USD`;},
      GetOrders(){on('open_orders',{orders:1});return [{Id:'fixture-pending-noneconomic'}];},
      SetContractType(role){const result=role===failRole?null:role;if(result)activeRole=role;on('select maturity',{requested:role,carried:activeRole,result});return result;},
      GetDepth(){on('depth',{role:activeRole});return frames[loop].books[roles.indexOf(activeRole)];},
      GetRecords(period){const count=frames[loop].records??51;on('records',{role:activeRole,period,count});return Array.from({length:count},()=>({Close:100}));},
      GetPosition(){on('position',{retainedLong});return retainedLong?[{ContractType:'this_week',Type:0,Amount:retainedLong,Price:100}]:[];},
      SetDirection(value){direction=value;on('direction',{value});},
    },
  };
  if(helper==='fixture') env.$ = {
    set_params(...args){on('template settings',{parameters:JSON.parse(JSON.stringify(args))});},
    retry_get_account(){const snapshot={account_rights:10,keep_deposit:1,profit_real:0,profit_unreal:0,risk_rate:frames[loop].risk??11};return {Stocks:10,Info:{info:{[asset.toLowerCase()]:snapshot}}};},
    get_exchange_id(){return `Futures_OKCoin_${asset}_USD`;},
    get_ChinaTimeString(){return 'fixture';},
    perform_limited_order(action,_,price,quantity,flag,kind,requestedDirection){
      assert.equal(requestedDirection,direction);
      let returns=0;
      if(updateOnOpen && direction==='buy') {returns=37;retainedLong+=37;}
      if(updateOnOpen && direction==='closebuy' && activeRole==='this_week'){returns=quantity;retainedLong-=quantity;}
      orders.push({loop,role:activeRole,action,direction,price,quantity,flag,kind,returned:returns});
      return returns;
    },
  };
  try {program.runInNewContext(env,{timeout:1000,contextCodeGeneration:{strings:false,wasm:false}});} catch(error) {if(error!==stop)issue={type:error.name,message:error.message};}
  return {issue,events,orders,retainedLong};
}

const absent = run({frames:[{books:flatBooks}],helper:'none'});
assert.equal(absent.issue.type,'ReferenceError');
assert.deepEqual(absent.events,[]);
const btc=run({asset:'BTC',frames:[{books:flatBooks}]});
const eth=run({asset:'ETH',frames:[{books:flatBooks}]});
for (const lane of [btc,eth]) {
  assert.equal(lane.issue.type,'TypeError');
  assert.match(lane.issue.message,/account_rights/);
  assert.equal(lane.events.filter(e=>e.name==='records').length,3);
  assert.deepEqual(lane.orders,[]);
}
const realSampleReadiness = JSON.parse(fs.readFileSync(path.join(root,'market643.json'),'utf8'));
const dayReadiness = {};
for (const asset of ['BSV','BTC','ETH']) {
  const layout = realSampleReadiness.assets[asset];
  const firstSnapshot = layout.causal_five_minute_snapshot.roles;
  const books=roles.map(role=>{const v=firstSnapshot[role];return depth(+v.bid_price,+v.ask_price,+v.bid_amount,+v.ask_amount);});
  const records=layout.trade_hours['this_week'].nonempty_h1_bars_available_before_first_five_min_cut;
  assert.ok(records<=1);
  const lane = run({asset,frames:[{books,records}]});
  assert.equal(lane.issue,null);
  assert.deepEqual(lane.events.filter(e=>e.name==='records').map(e=>[e.role,e.period,e.count]),[['this_week',3600,records]]);
  assert.deepEqual(lane.orders,[]);
  dayReadiness[asset]=lane;
}
const unmatched = run({frames:[{books:openRiskBooks},{books:openRiskBooks,risk:10},{books:openRiskBooks},{books:flatBooks}],updateOnOpen:true});
assert.equal(unmatched.issue,null);
assert.deepEqual(unmatched.orders.map(o=>[o.loop,o.role,o.action,o.direction,o.quantity,o.returned]),[
  [0,'this_week','buy','buy',100,37], [0,'next_week','buy','sell',37,0],
  [2,'this_week','buy','buy',100,37], [2,'next_week','buy','sell',37,0],
  [3,'quarter','sell','closebuy',0,0], [3,'next_week','sell','closebuy',0,0], [3,'this_week','sell','closebuy',74,74],
]);
assert.deepEqual(unmatched.events.filter(e=>e.name==='sleep').map(e=>e.retainedLong),[37,37,74,0]);
const failedAlias = run({frames:[{books:flatBooks}],failRole:'quarter'});
assert.equal(failedAlias.issue,null);
assert.deepEqual(failedAlias.events.filter(e=>e.name==='records').map(e=>e.role),['this_week','next_week','next_week']);
assert.equal(failedAlias.events.find(e=>e.requested==='quarter').result,null);

const result = {source_sha256:hash(raw),javascript_sha256:hash(source),absence:absent,unmodified_asset_account_gates:{BTC:btc,ETH:eth},dayReadiness,controlled_unmatched_branch:unmatched,controlled_failed_alias:failedAlias};
const file=path.join(root,'runtime643.json');
fs.writeFileSync(file,JSON.stringify(result,null,2)+'\n');
console.log('Verified archive-only warmup, original BTC/ETH account gates, one-sided close/re-entry and failed alias diagnostics',hash(fs.readFileSync(file)));
