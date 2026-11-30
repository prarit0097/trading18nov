'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const gzip = require('node:zlib');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const path = require('node:path');

const file = name => path.join(__dirname, name);
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const input = fs.readFileSync(file('study.json.gz'));
const job = JSON.parse(gzip.gunzipSync(input));
const output = process.argv[2];
const control = output.startsWith('control');
const cutoff = Symbol('end of study');
const markets = ['BTC-USD-260925','BTC-USD-260904'];

function messages(job, side) {
  const key = markets[side];
  const book = job.books[key], tape = job.prints[key];
  let depthAt = 0, tradeAt = 0;
  let previous = null;
  let delivered = [];
  while (depthAt+1 < book.length && book[depthAt+1][0] <= job.start) depthAt++;
  while (tradeAt+1 < tape.length && tape[tradeAt+1][0] <= job.start) tradeAt++;
  assert.ok(book[depthAt][0] <= job.start && tape[tradeAt][0] <= job.start);
  function offer(t) {
    const [depthTime,bids,asks] = book[depthAt];
    const [printTime, , last] = tape[tradeAt];
    const fingerprint = [bids[0][0], asks[0][0], last].join('/');
    if (fingerprint === previous) return;
    previous = fingerprint;
    const quote = {
      instrument_id:key,last:String(last/10),best_bid:String(bids[0][0]/10),best_ask:String(asks[0][0]/10),
      depthTime, printTime,
    };
    delivered.push({time:t+(control ? [20,0][side] : [0,2][side]), eventTime:t, side, quote});
  }
  offer(job.start);
  for (;;) {
    const nextDepth = book[depthAt+1]?.[0] ?? Infinity;
    const nextPrint = tape[tradeAt+1]?.[0] ?? Infinity;
    const t = Math.min(nextDepth,nextPrint);
    if (t>job.end) break;
    while (book[depthAt+1]?.[0]===t) depthAt++;
    while (tape[tradeAt+1]?.[0]===t) tradeAt++;
    offer(t);
  }
  return delivered;
}
function replay(job) {
  const inOrder=markets.flatMap((_,s)=>messages(job,s)).sort((a,b)=>a.time-b.time||a.side-b.side);
  assert.ok(inOrder.length>10);
  let now=job.start, messageAt=0, delivered=0, stale=0;
  let sourceStatuses=0, plots=0, depths=[0,0];
  let lastRead, sourceBooks=[null,null], bids=[], asks=[];
  let nextMark=job.start+500, markCount=0;
  const balance = 0.1;
  let fees = 0, realized = 0, markedDD=0, peak=2*balance;
  let markedState, minExitSpread=Infinity, openPredicateStart;
  let remainingAtFirst = [0,0];
  const lots = [[],[]], orders=[], closed=[];
  const venue = markets.map(name => job.books[name]);
  const knownDirections = [];
  function updateDepth() {
    venue.forEach((book,side)=>{
      while(book[depths[side]+1]?.[0]<=now)depths[side]++;
      const [,rawBids,rawAsks]=book[depths[side]];
      bids[side]=rawBids.map(row=>[...row]);
      asks[side]=rawAsks.map(row=>[...row]);
    });
  }
  function mark() {
    const legs=markets.map((market,side)=>{
      const [,b,a]=venue[side][depths[side]];
      const mid=(b[0][0]+a[0][0])/20;
      let pnl=0, netContracts=0;
      for(const x of lots[side]){
        netContracts+=x.q*x.sign;
        pnl+=x.q*100*x.sign*(1/x.p-1/mid);
      }
      return {market, mid, netContracts, pnl};
    });
    const gross=realized+legs.reduce((a,x)=>a+x.pnl,0);
    const equity=2*balance+gross-fees;
    peak=Math.max(peak,equity);
    markedDD=Math.max(markedDD,peak-equity);
    markCount++;
    markedState={time:now,legs,gross,equity,fees,realized};
  }
  const runtime = markets.map((market,side)=>({
    SetContractType(name) {
      assert.equal(name,['quarter','this_week'][side]);
      return market;
    },
    SetDirection(direction) {
      assert.ok(['buy','sell','closebuy','closesell'].includes(direction));
      knownDirections[side]=direction;
    },
    Go(method, price, qty) {
      const direction=knownDirections[side];
      const buy=method==='Buy', sign=buy?1:-1;
      assert.equal(buy,['buy','closesell'].includes(direction));
      assert.equal(price,-1);
      assert.equal(qty,1);
      const levels=buy?asks[side]:bids[side], order={
        id:orders.length+1,market,time:now,direction,method,orderType:'market',qty,
        depthTime:venue[side][depths[side]][0],
        signal:sourceBooks.map(x=>({time:x.time,eventTime:x.eventTime,quote:x.quote})), fills:[],
      };
      let required=qty*10;
      for(const level of levels) {
        const take=Math.min(required,level[1]);
        if(!take)continue;
        level[1]-=take;required-=take;
        const q=take/10,p=level[0]/10,fee=q*100/p*0.0005;
        fees+=fee;
        let fragments=take;
        if(direction.startsWith('close')) {
          while(fragments) {
            const lot=lots[side][0];
            assert.equal(lot.sign,-sign);
            const n=Math.min(fragments,Math.round(lot.q*10));
            const amount=n/10;
            const pnl=amount*100*lot.sign*(1/lot.p-1/p);
            const net=pnl-(lot.fee*amount/lot.q)-(fee*amount/q);
            realized+=pnl;
            closed.push({entry:lot.id,exit:order.id,amount,pnl,net});
            lot.fee-=lot.fee*amount/lot.q;
            lot.q-=amount;
            fragments-=n;
            if(Math.round(lot.q*10)===0)lots[side].shift();
          }
        }else{
          lots[side].push({id:order.id,p,q,sign,fee});
        }
        order.fills.push({p,q,fee});
        if(!required)break;
      }
      assert.equal(required,0,'displayed top 16 depth insufficient for this market intent');
      orders.push(order);
      return {wait:()=>order.id};
    },
  }));
  let subscribed=false;
  env();
  function env() {
    updateDepth();
    mark();
    const scope={
      ...job.params,exchanges:runtime,
      Dial(uri){
        assert.equal(uri.split('|')[0],'wss://real.okex.com:8443/ws/v3');
        assert.ok(uri.includes('compress=gzip_raw&mode=recv&reconnect=true&payload='));
        return {
          write(text){
            const payload=JSON.parse(text);
            assert.equal(payload.op,'subscribe');
            assert.deepEqual(payload.args,markets.map(m=>'futures/ticker:'+m));
            subscribed=true;
          },
          read(mode){
            assert.equal(mode,-2);
            assert.ok(subscribed);
            const first=messageAt;
            while(inOrder[messageAt]?.time<=now)messageAt++;
            if(first===messageAt)return '';
            delivered++;stale+=messageAt-first-1;
            lastRead=inOrder[messageAt-1];
            sourceBooks[lastRead.side]=lastRead;
            return JSON.stringify({table:'futures/ticker',data:[lastRead.quote]});
          }
        };
      },
      Log(){},
      LogStatus(){sourceStatuses++;},
      _D:()=>String(now),
      $:{
        PlotLine(){
          const [a,b]=sourceBooks.map(x=>x.quote);
          const closeSpread=Number(a.best_ask)-Number(b.best_bid);
          minExitSpread=Math.min(minExitSpread,closeSpread);
          if(plots===0)openPredicateStart=Number(a.best_bid)-Number(b.best_ask);
          plots++;
        },
      },
      Sleep(ms){
        assert.equal(ms,10);
        if(now+ms>job.end)throw cutoff;
        now+=ms;
        updateDepth();
        if(now>=nextMark){
          mark();
          nextMark+=500;
        }
      },
    };
    try {
      vm.runInNewContext(job.source+'\nmain();',scope,{timeout:60000,filename:'FMZ-1126.js',contextCodeGeneration:{strings:false,wasm:false}});
      assert.fail('original main unexpectedly returned');
    } catch(err) {
      if(err!==cutoff)throw err;
    }
  }
  return {orders,closed,delivered,discardedUndelivered:stale,sourceStatuses,plots,markCount,markedState,markedDD,minExitSpread,openPredicateStart,transport_delay_ms:control?[20,0]:[0,2]};
}

try {
  const receipt=replay(job);
  receipt.input_sha256=digest(input);
  receipt.script_sha256=digest(Buffer.from(job.source));
  receipt.worker_sha256=digest(fs.readFileSync(__filename));
  fs.writeFileSync(file(output),gzip.gzipSync(JSON.stringify(receipt)));
} catch(err) {
  fs.writeFileSync(file('failure.txt'),String(err.stack||err));
  process.exitCode=1;
}
