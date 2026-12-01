const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');
const root = process.argv[2] || '.';
const src = fs.readFileSync(path.join(root,'source831.md'));
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(src),'6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f');
const body = src.toString('utf8').match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(hash(body),'fe44700e0efdff4e39e12f25c0999564a3b99e4f7f4041dbfe2061ab53e292ed');
const epoch=1563235200000;
const truncate = (value,digits=8)=>Math.trunc((value+Math.sign(value)*1e-13)*10**digits)/10**digits;
const normalize = value=>Math.round(value*1e9)/1e9;

function replay({pair='ETH_BCH',frames,receipts}) {
  let clock = 0;
  let frame = 0;
  let actualBase = 0;
  let receiptIndex = 0;
  const orders = new Map();
  const events = [];
  const state = [];
  const note = (event,data={})=>events.push({event,frame,clock,...data});
  function submit(side,p,q){
    const receipt=receipts[receiptIndex];
    assert.ok(receipt,`Unexpected ${side} at ${p}`);
    assert.equal(receipt.side,side);
    receiptIndex+=1;
    const id=`fixture-${receiptIndex}`;
    orders.set(id,{receipt,price:p,touched:false});
    note('order_intent',{side,price:p,quantity:q,id});
    return id;
  }
  const ex={
    GetCurrency:()=>pair,GetName:()=> 'CoinEx fixture',
    GetAccount(){note('account',{base:normalize(actualBase)});return {Balance:10,FrozenBalance:0,Stocks:actualBase,FrozenStocks:0};},
    GetTicker(){const snapshot=frames[frame].last;note('ticker',{price:snapshot});return {Last:snapshot};},
    GetDepth(){const last=frames[frame].last;note('depth');return {Asks:[{Price:last+0.001}],Bids:[{Price:last-0.001}]};},
    GetRecords(){note('records');return Array.from({length:51},()=>({Close:frames[frame].last}));},
    Buy: (p,q)=>submit('buy',p,q),Sell: (p,q)=>submit('sell',p,q),
    GetOrder(id){
      const entry=orders.get(id);
      const receipt=entry.receipt;
      assert.equal(entry.touched,false);
      entry.touched=true;
      actualBase=normalize(actualBase+(receipt.side==='buy'?receipt.fill:-receipt.fill));
      assert.ok(actualBase>=0);
      note('status',{id,side:receipt.side,seenFill:receipt.fill,filledAll:receipt.closed});
      return {Price:entry.price,AvgPrice:receipt.avg,DealAmount:receipt.fill,Status:receipt.closed?1:0};
    },
    CancelOrder(id){
      const item=orders.get(id).receipt;
      assert.equal(item.closed,false);
      const delayedFill=item.extraAfterRead??0;
      actualBase=normalize(actualBase+(item.side==='buy'?delayedFill:-delayedFill));
      note('cancel',{id,side:item.side,fixtureFillAfterRead:delayedFill,actualBase});
      return true;
    },
  };
  const supplied={
    exchange:ex,ORDER_STATE_CLOSED:1,_N:truncate,_C:(f,...args)=>f(...args),_CDelay(){},
    Log(){},Date:class extends Date {constructor(...args){super(...(args.length?args:[epoch+clock]));}},
    Sleep(ms){note('sleep',{ms});clock+=ms;},
    // Indicator outputs are fixture controls for existing branches, not historical technical analysis.
    TA:{ATR:()=>[0.1,0.1],Highest:()=>2.01,Lowest:()=>1.99,RSI(_recs,period){return period===6?[30,31,32,33,frames[frame].prior,frames[frame].rsi]:[30,31,32,33,34,35];}},
  };
  const evalSource=new vm.Script(body+'\nvar subject = ExchangProcessor.createNew(exchange); subject.init_obj();',{filename:'pinned-831.js'});
  const context=vm.createContext(supplied,{codeGeneration:{strings:false,wasm:false}});
  evalSource.runInContext(context,{timeout:1000});
  for(frame=0;frame<frames.length;frame++){
    vm.runInContext('subject.work()',context,{timeout:1000});
    const tables=JSON.parse(context.subject.logstatus.split('`')[1]);
    state.push({frame,source_positions:tables[0].rows,actualBase,source_reported_pnl:context.subject.logprofit,history:tables[2].rows});
  }
  assert.equal(receiptIndex,receipts.length);
  return {pair,events,state};
}
const up={last:2,prior:40,rsi:42};
const release={last:2.005,prior:58,rsi:60};
const entry={side:'buy',fill:0.06,avg:2,closed:true};
const complete={side:'sell',fill:0.06,avg:2.005,closed:true};
const completeFixture=replay({frames:[up,release],receipts:[entry,complete]});
assert.equal(completeFixture.state[1].actualBase,0);
assert.equal(completeFixture.state[1].source_positions.length,0);
assert.ok(Math.abs(completeFixture.state[1].source_reported_pnl-0.00017985)<1e-12);
const noPairPresets={};
for(const pair of ['ETH_BTC','BSV_BTC','BTC_USDT','ETH_USDT']) {
  const result=replay({pair,frames:[up],receipts:[]});
  assert.equal(result.events.filter(e=>e.event==='order_intent').length,0);
  noPairPresets[pair]={frames:result.state.length,orderIntents:0,tickerReads:result.events.filter(e=>e.event==='ticker').length};
}
const simultaneous=replay({frames:[{last:2,prior:59,rsi:61}],receipts:[entry,{...complete,avg:2}]});
const sameOrders=simultaneous.events.filter(e=>e.event==='order_intent');
assert.equal(sameOrders.length,2);
assert.equal(sameOrders[0].price,sameOrders[1].price);
assert.equal(sameOrders[1].clock-sameOrders[0].clock,120000);
assert.equal(simultaneous.events.filter(e=>e.event==='ticker').length,2); // init read and work read only
const buyCancel=replay({frames:[up],receipts:[{...entry,closed:false,extraAfterRead:0.02}]});
assert.equal(buyCancel.state[0].actualBase,0.08);
assert.equal(buyCancel.state[0].source_positions[0][0],0.06);
assert.equal(buyCancel.events.filter(e=>e.event==='status').length,1);
const dust=replay({frames:[up,release],receipts:[{...entry,fill:0.04},{...complete,fill:0.032,closed:false}]});
assert.equal(dust.state[1].actualBase,0.008);
assert.equal(dust.state[1].source_positions.length,0);
assert.equal(dust.events.filter(e=>e.event==='order_intent').length,2);
const partialMarket=replay({frames:[up,release],receipts:[{...entry,fill:0.1},{...complete,fill:0.03,closed:false},{side:'sell',fill:0.04,avg:2.004,closed:false}]});
assert.deepEqual(partialMarket.events.filter(e=>e.event==='order_intent').map(x=>[x.side,x.price,normalize(x.quantity)]),[['buy',2,0.1],['sell',2.005,0.1],['sell',-1,0.07]]);
assert.equal(partialMarket.state[1].actualBase,0.03);
assert.equal(partialMarket.state[1].source_positions.length,0);
assert.equal(partialMarket.state[1].history.at(-1)[2],-1);
assert.equal(partialMarket.events.filter(e=>e.event==='cancel').length,1);
const result={documentSha256:hash(src),sourceSha256:hash(body),scope:'Controlled VM fixtures using the unmodified FMZ source. Given mock prices, indicator values, fill sizes and statuses only test behavior. They are not recorded trades, a backtest or a forecast.',noPairPresets,completeFixture,simultaneous,buyCancel,dust,partialMarket};
const output=path.join(root,'runtime831.json');
fs.writeFileSync(output,JSON.stringify(result,null,2)+'\n');
console.log('Verified fee ledger calculation, published symbol gates, stale exit and post-cancel inventory discrepancies',hash(fs.readFileSync(output)));
