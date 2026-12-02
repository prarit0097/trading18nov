const assert = require('node:assert/strict');
const fs = require('node:fs');
const crypto = require('node:crypto');
const vm = require('node:vm');
const path = require('node:path');
const [dir, sourceFile, hostFile] = process.argv.slice(2);
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const md = fs.readFileSync(sourceFile);
assert.equal(hash(md), 'a1797fda315a7468d1f665412e8eefe2d90242bb678e954265f58bfeabc83df8');
const source = md.toString('utf8').match(/[\x60]{3}\s*javascript\r?\n([\s\S]+?)\r?\n[\x60]{3}/)[1];
assert.equal(hash(source.trim()), 'e9ecc4457e5e537a34d4f73c9b05f9a01f0a1edf5778898bc8ecbc1a1ce3d848');
const script = new vm.Script(source + '\nmain()', {filename:'pinned-fmz-5092.js'});
const load = filename => fs.readFileSync(path.join(dir,filename));
const parse = filename => JSON.parse(load(filename));
const booksFile=load('selected-book.json'), tradesFile=load('selected-trades.json');
assert.equal(hash(booksFile), parse('capture-receipts.json').book.selected_sha256);
assert.equal(hash(tradesFile), parse('trade-validation.json').trade_input_sha256);
const books=JSON.parse(booksFile), trades=JSON.parse(tradesFile);
const nativeStart=1782864000000, stop=nativeStart+720000;
const start = books[0][0];
assert.ok(start >= nativeStart && start < nativeStart+2000);
const params={BurstThresholdPct:0.00005,BurstThresholdVol:10,MinStock:0.1,CalcNetInterval:60,BalanceTimeout:10000,TickInterval:280};
const host=fs.readFileSync(hostFile,'utf8');
const hostHash=hash(host);
assert.equal(hostHash,'423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d');
const section=(from,to)=>{
  const first=host.indexOf(from),last=host.indexOf(to,first+from.length);
  assert.ok(first>=0&&last>first);
  return host.slice(first,last);
};
const rounding=section('function toNonExponential(', 'Module.process=new SandboxProcess')+
  ';var i={};'+section('i._N=function(', ',i._C=function')+';i._N;';
const precise=new vm.Script(rounding,{filename:'official-fmz-rounding.js'}).runInNewContext({});
assert.equal(precise(1.234567),1.2345);
const methods={_C:fn=>fn(),_N:precise,
               _:{reduce:(a,f,n)=>a.reduce(f,n),min:a=>Math.min(...a),max:a=>Math.max(...a)}};
const finished = Symbol('bounded end');
const firstIntent = Symbol('first observed source request');
const inputCash=(+books[0][3]+ +books[0][5])/2;
function run({limit,reverse,tradeDelay}) {
  let now=start, poll=0, bookCursor=0, tradeCursor=-1, order=null;
  let accountReads=0, completePolls=0, maximumBookAge=0, minimumClosedPositionWeight=1, maximumClosedPositionWeight=0;
  let bookSnapshot, tradeSample, status;
  const loggedBidMarks=[];
  const bookAt=t=>{
    while (bookCursor+1<books.length && books[bookCursor+1][0]<=t) bookCursor++;
    const row=books[bookCursor];
    assert.ok(t>=row[0] && row[0]>=Math.max(row[1],row[2]));
    maximumBookAge=Math.max(maximumBookAge,t-Math.min(row[1],row[2]));
    bookSnapshot=row;
    return {Bids:[3,7,11].map(i=>({Price:+row[i],Amount:+row[i+1]})), Asks:[5,9,13].map(i=>({Price:+row[i],Amount:+row[i+1]}))};
  };
  const intent=(side,price,size)=>{
    const decisionTimestamp=bookSnapshot[1];
    const row=bookAt(now);
    order={time:new Date(now).toISOString(), poll, side,price,size,
      decisionBookTimestamp:new Date(decisionTimestamp).toISOString(),
      arrivalBook:{bid:row.Bids[0],ask:row.Asks[0]},lastTrade:tradeSample.at(-1),status};
    throw firstIntent;
  };
  const exchange={
    GetTrades() {
      if (now>=stop) throw finished;
      ++poll;
      while(tradeCursor+1<trades.length && trades[tradeCursor+1][0]+tradeDelay<=now) ++tradeCursor;
      const selected=trades.slice(Math.max(0,tradeCursor+1-limit),tradeCursor+1);
      assert.ok(selected.length && selected.every(x=>x[0]+tradeDelay<=now));
      tradeSample=selected.map(x=>({Id:x[1],Price:+x[2],Amount:+x[3],Time:x[0]}));
      return reverse ? [...tradeSample].reverse() : tradeSample;
    },
    GetDepth(){return bookAt(now);},
    GetAccount(){++accountReads;return {Balance:inputCash,Stocks:1,FrozenBalance:0,FrozenStocks:0};},
    GetOrders(){return [];},
    Buy:(price,size)=>intent('buy',price,size),
    Sell:(price,size)=>intent('sell',price,size),
    CancelOrder:()=>assert.fail('Unexpected order cancel'),
    GetOrder:()=>assert.fail('Unexpected order status request')
  };
  try {
    script.runInNewContext({...params,...methods,exchange,
      Date:class extends Date {constructor(...a){super(...(a.length?a:[now]));}},
      Log(){},LogProfit(value){loggedBidMarks.push([now,value]);},LogStatus(...a){
        status=a.slice(1);
        const weight=a[4]/(a[4]+inputCash);
        minimumClosedPositionWeight=Math.min(minimumClosedPositionWeight,weight);
        maximumClosedPositionWeight=Math.max(maximumClosedPositionWeight,weight);
      },
      Sleep(ms){
        assert.ok(ms===280||ms===10000);
        if (now+ms>stop) throw finished;
        now+=ms;
        if(ms===280)++completePolls;
      }
    },{timeout:10000,contextCodeGeneration:{strings:false,wasm:false}});
    assert.fail('Unexpected end');
  } catch(error) {if(error!==finished && error!==firstIntent)throw error;}
  return {limit,reverse,tradeDelay,poll,completePolls,accountReads,maximumBookAge,minimumClosedPositionWeight,maximumClosedPositionWeight,order,loggedBidMarks};
}
const comparisons=[];
for (const limit of [20,50,100,200,500,trades.length])
  for (const reverse of [false,true])
    for (const tradeDelay of [0,100,250])comparisons.push(run({limit,reverse,tradeDelay}));
const sweep={scenarios:0,completedPolls:0,accountReads:0,orders:0,complete_no_order:0,thresholds:{}};
for(let limit=1;limit<=500;limit++){
  for(const tradeDelay of [0,100,250]){
    const result=run({limit,reverse:false,tradeDelay});
    if(result.order){
      sweep.orders++;
      const lane=sweep.thresholds[tradeDelay] ??= {count:0,first:null,last:null};
      const event={limit,completePolls:result.completePolls,...result.order};
      lane.first ??= event;
      lane.last=event;
      lane.count++;
    }else{
      assert.equal(result.completePolls,70);
      assert.equal(result.accountReads,71);
      assert.deepEqual(result.loggedBidMarks,comparisons[0].loggedBidMarks);
      sweep.complete_no_order++;
    }
    if(limit===100)assert.equal(result.order,null);
    sweep.scenarios++;
    sweep.completedPolls+=result.completePolls;
    sweep.accountReads+=result.accountReads;
  }
}
const marks=comparisons[0].loggedBidMarks;
assert.ok(marks.length>0&&marks.length<=12);
let peak=marks[0][1], markedDrawdown=0, markedDrawdownFraction=0;
for(const [,equity] of marks){
  peak=Math.max(peak,equity);
  markedDrawdown=Math.max(markedDrawdown,peak-equity);
  markedDrawdownFraction=Math.max(markedDrawdownFraction,(peak-equity)/peak);
}
const last=books.findLast(q=>q[0]<stop);
const inventoryMark={currency:'USDT',source_marks:marks,peak,markedDrawdown,markedDrawdownFraction,
  terminal_as_of_best_bid_mark:inputCash+Number(last[3]),
  gain_on_unchanged_inventory_from_initial_source_mark:inputCash+Number(last[3])-marks[0][1]};
const outcome={sweep,inventoryMark,start:new Date(start).toISOString(),stop:new Date(stop).toISOString(),inputCash,
  source_sha256:hash(source.trim()), fmz_numeric_bundle_sha256:hostHash, book_sha256:hash(booksFile), trade_sha256:hash(tradesFile),comparisons};
fs.writeFileSync(path.join(dir,'market-first-intent.json'),JSON.stringify(outcome,null,2)+'\n');
console.log(comparisons.map(x=>[x.limit,x.reverse,x.tradeDelay,x.poll,x.order?.side,x.order?.size,x.order?.price,x.order?.time]));
