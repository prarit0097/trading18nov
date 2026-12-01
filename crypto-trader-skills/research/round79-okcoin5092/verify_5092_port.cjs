const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = process.argv[2] || '.';
const file = fs.readFileSync(path.join(root,'5092.md'));
const digest = data => crypto.createHash('sha256').update(data).digest('hex');
assert.equal(digest(file),'a1797fda315a7468d1f665412e8eefe2d90242bb678e954265f58bfeabc83df8');
const source = file.toString('utf8').match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
const params = {BurstThresholdPct:0.00005,BurstThresholdVol:10,MinStock:0.1,CalcNetInterval:60,BalanceTimeout:10000,TickInterval:280};
const round = (number, decimals = 8) => Math.trunc((number + 1e-12)*10**decimals)/10**decimals;
const compatibleHelpers = {
  ...params, _C:fn=>fn(), _N:round, ORDER_STATE_PENDING:0, ORDER_STATE_CLOSED:1, ORDER_STATE_CANCELED:2,
  _:{reduce:(data,fn,seed)=>data.reduce(fn,seed),max:data=>Math.max(...data),min:data=>Math.min(...data)},
  Log(){},LogProfit(){},LogStatus(){},
};
const book = (mid, levels=3) => ({Bids:Array.from({length:levels},(_,i)=>({Price:mid-0.1-i*0.1,Amount:0.2})),Asks:Array.from({length:levels},(_,i)=>({Price:mid+0.1+i*0.1,Amount:0.2}))});
const stop = Symbol('diagnostic stop');

function run({mids, mode, quoteLevels = 3, volume = 24}) {
  const events = [];
  let poll = 0;
  let time = 0;
  let lastOrder;
  let orderCount = 0;
  let orderReads = 0;
  const record = (event,details={}) => {events.push({event,poll,time,...details});};
  const order = (side,price,size) => {
    orderCount++;
    lastOrder = {side,price,size,id:`fixture-${orderCount}`};
    record('order_intent',lastOrder);
    return mode === 'reject' ? false : lastOrder.id;
  };
  const context = {
    ...compatibleHelpers, Date:class extends Date {constructor(){super(1484006400000+time);}},
    Sleep(ms){
      record('sleep',{ms});time+=ms;
      if (mode === 'reject' && ms===400 && orderCount===3) throw stop;
    },
    exchange:{
      GetTrades(){if(poll===mids.length)throw stop;poll++;record('trades');return [{Id:poll,Price:mids[poll-1],Amount:volume,Time:time}];},
      GetDepth(){record('depth',{levels:quoteLevels});return book(mids[poll-1],quoteLevels);},
      GetAccount(){record('account');return {Balance:6000,FrozenBalance:0,Stocks:1,FrozenStocks:0};},
      GetOrders(){record('open_orders');return [];},
      Buy:(price,size)=>order('buy',price,size), Sell:(price,size)=>order('sell',price,size),
      CancelOrder(id){record('cancel',{id});},
      GetOrder(id){
        assert.equal(id,lastOrder.id);orderReads++;
        record('order_read',{id});
        if (mode==='no_status') {if(orderReads===4)throw stop;return null;}
        if (mode==='controlled_partial' && orderCount===1 && orderReads===1) return {Status:0,DealAmount:0};
        if (mode==='controlled_partial' && orderCount===1 && orderReads===2) return {Status:2,DealAmount:0.20};
        return {Status:1,DealAmount:lastOrder.size};
      },
    }
  };
  try {
    const program = new vm.Script(source+'\nmain();',{filename:'pinned-fmz-5092.js'});
    program.runInNewContext(context,{timeout:1200,contextCodeGeneration:{strings:false,wasm:false}});
    assert.fail('Unbounded source settled unexpectedly');
  } catch(error) {if(error!==stop)throw error;}
  return {events,order_count:orderCount,order_reads:orderReads};
}

const flat = run({mids:[6000,6000,6000],mode:'no_signal'});
assert.deepEqual(flat.events.filter(e=>e.event==='trades').map(e=>e.time),[0,10280,20560]);
assert.deepEqual(flat.events.filter(e=>e.event==='sleep').map(e=>e.ms),[10000,280,10000,280,10000,280]);
assert.equal(flat.order_count,0);
const missingLevels = run({mids:[6000,6000,6001],mode:'no_signal',quoteLevels:2});
assert.equal(missingLevels.order_count,0);
const weakVolume = run({mids:[6000,6000,6001],mode:'no_signal',volume:0.2});
assert.equal(weakVolume.order_count,0);
const partial = run({mids:[6000,6000,6001],mode:'controlled_partial'});
assert.equal(partial.order_count,2);
assert.equal(partial.order_reads,3);
const partialOrders = partial.events.filter(e=>e.event==='order_intent');
assert.ok(Math.abs(partialOrders[1].size-(partialOrders[0].size-0.2)*0.9)<1e-12);
assert.equal(partialOrders[0].side,'buy');
assert.ok(partialOrders[0].price >5999.90+1 && partialOrders[0].price < 6000.10+1);
assert.equal(partial.events.find(e=>e.event==='cancel').time-partialOrders[0].time,400);
const reverse = run({mids:[6000,6000,5999],mode:'controlled_full'});
assert.equal(reverse.order_count,1);
assert.equal(reverse.events.find(e=>e.event==='order_intent').side,'sell');
const reject = run({mids:[6000,6000,6001],mode:'reject'});
const rejectedOrders = reject.events.filter(e=>e.event==='order_intent');
assert.equal(rejectedOrders.length,3);
assert.equal(reject.order_reads,0);
assert.deepEqual(rejectedOrders.map(e=>[e.size,e.price]),Array(3).fill([rejectedOrders[0].size,rejectedOrders[0].price]));
assert.deepEqual(rejectedOrders.map(e=>e.time-rejectedOrders[0].time),[0,400,800]);
const noStatus = run({mids:[6000,6000,6001],mode:'no_status'});
assert.equal(new Set(noStatus.events.filter(e=>e.event==='order_read').map(e=>e.time)).size,1);
assert.equal(noStatus.order_reads,4);

function seededTrades(newTrades) {
  const seedContext = {...compatibleHelpers,exchange:{GetTrades:()=>newTrades}};
  const program = new vm.Script(source+'\nvar player = LeeksReaper(); player.updateTrades();');
  program.runInNewContext(seedContext,{timeout:1000,contextCodeGeneration:{strings:false,wasm:false}});
  return {vol:seedContext.player.vol,seed_price:Number(seedContext.player.prices[0]),latestId:seedContext.player.lastTradeId};
}
const first = {Id:11,Price:6000,Amount:2,Time:200};
const second = {Id:12,Price:6001,Amount:5,Time:300};
const ordered = seededTrades([first,second]);
const reversed = seededTrades([second,first]);
assert.deepEqual(ordered,{vol:2.1,seed_price:6001,latestId:12});
assert.deepEqual(reversed,{vol:1.5,seed_price:6000,latestId:12});

const proof = {source_document_sha256:digest(file),javascript_sha256:digest(source),params,mode:'Controlled disjoint decisions and acknowledgements with synthetic snapshots. Not historical trades or economic results.',flat,missingLevels,weakVolume,partial,reverse,reject,noStatus,tradeOrderSensitivity:{ordered,reversed}};
const out = path.join(root,'runtime_5092_diagnostic.json');
fs.writeFileSync(out,JSON.stringify(proof,null,2)+'\n');
console.log('Verified exact FMZ clock, minimum depth, volume sensitivity, order path, partial sizing and rejection behavior',digest(fs.readFileSync(out)));
