const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {createHash}=require("node:crypto");
const {gunzipSync,gzipSync}=require("node:zlib");
const nativeProcess=require("node:process");
const Library=require("./fmz-wasm-engine.cjs");

const sha=raw=>createHash("sha256").update(raw).digest("hex");
const read=name=>fs.readFileSync(path.join(__dirname,name));
const stop=Symbol("completed scope");
const BALANCE=1, FACE=100, QTY=100, TAKER=0.0005, MAKER=0.0002, LONG=0, SHORT=1, US=1000000;
function replay(day,tape,job,ta,micro){
  const {start,source_start:begin,end,data}=tape;
  assert.equal(tape.symbol,"BTC-USD-SWAP");
  assert.equal(begin-start,9000);
  assert.equal(end-begin,18000);
  assert.ok(tape.proof.derivative_ticker.observed_funding_timestamps_us.every(t=>t<begin*US||t>=end*US));
  let row=0, cash=BALANCE, direction=null, tickerSeen=null, event=0;
  const lots={long:[],short:[]}, pending=[], fills=[], rejections=[], matched=[];
  const takerUsed=new Map();
  const positionQty=side=>lots[side].reduce((sum,lot)=>sum+lot.qty,0);
  const nav=mark=>{
    let u=0;
    for (const [name,multiplier] of [["long",1],["short",-1]]) {
      for (const lot of lots[name]) u+=multiplier*lot.qty*FACE*(1/lot.price-1/mark);
    }
    return u;
  };
  const bars=[], orders=[], marks=[], counts={updates:0,sleep:0,ticker:0,MA:0};
  function advance(){
    for(const [t,o,h,l,c] of data.trades[row]){
      const index=(t-start)/300;
      assert.equal(index,Math.floor(index));
      assert.ok(index<=bars.length&&t<=start+row);
      bars[index]={Time:t*1000,Open:o,High:h,Low:l,Close:c,Volume:0};
    }
  }
  while(row<=begin-start){
    advance();
    row++;
  }
  row--;
  assert.ok(bars.length>=30);
  const epoch=()=>start+row;
  const sideFor=direction=>["buy","closebuy"].includes(direction)?"long":"short";
  function mark(){
    const markInput=data.derivative_ticker[row];
    assert.ok(markInput&&markInput[0]<=epoch()*US);
    const value=markInput[2];
    const u=nav(value);
    assert.ok(cash+u>0.95*BALANCE);
    marks.push([epoch(),cash,positionQty("long"),positionQty("short"),value,u]);
  }
  function settle(order,qty,px,kind,witness,time){
    assert.ok(qty>0&&qty<=order.left);
    const fee=qty*FACE/px*(kind==="maker"?MAKER:TAKER);
    const side=sideFor(order.direction);
    let gross=0;
    const lotMatches=[];
    if (order.opening) {
      lots[side].push({order:order.id,qty,price:px,fee});
    } else {
      let remaining=qty;
      while (remaining) {
        const lot=lots[side][0];
        assert.ok(lot);
        const taken=Math.min(lot.qty,remaining);
        const basisFee=lot.fee*taken/lot.qty;
        const piece=(side==="long"?1:-1)*taken*FACE*(1/lot.price-1/px);
        lotMatches.push([lot.order,taken,piece,basisFee,fee*taken/qty]);
        matched.push([order.id,lot.order,taken,piece,basisFee,fee*taken/qty]);
        gross+=piece;
        lot.qty-=taken;
        lot.fee-=basisFee;
        if(!lot.qty) lots[side].shift();
        remaining-=taken;
      }
    }
    cash+=gross-fee;
    order.left-=qty;
    order.filled+=qty;
    order.fee+=fee;
    fills.push({id:order.id,time,side,qty,price:px,kind,witness,fee,gross,lotMatches});
  }
  function onPrint(tick,eventId){
    let available=tick[6];
    if (!available) return;
    // Strict price-through avoids treating an exact-touch trade as known queue priority.
    const isBuy=tick[4]==="buy";
    const eligible=pending.filter(o=>o.left&&o.side!== (isBuy?1:-1)
      &&tick[1]>o.time*US&&tick[2]>o.time*US&&
        (o.side>0?tick[5]<o.limit*10:tick[5]>o.limit*10));
    eligible.sort((a,b)=> (isBuy?a.limit-b.limit:b.limit-a.limit)||a.id-b.id);
    for (const order of eligible) {
      const portion=Math.min(available,order.left);
      if (!portion) break;
      available-=portion;
      settle(order,portion,order.limit,"maker",[eventId,tick[3],tick[5],tick[6]],tick[0]);
    }
  }
  function consumeThrough(sec){
    while (event<micro.signed.length&&micro.signed[event][0]<=sec*US) {
      onPrint(micro.signed[event],event);
      event++;
    }
  }
  function sleep(ms){
    assert.ok(ms===1000||ms===5000);
    counts.sleep++;
    for(let s=0;s<ms/1000;s++){
      mark();
      row++;
      advance();
      consumeThrough(epoch());
      if(epoch()===end)throw stop;
    }
  }
  function ticker(){
    const q=data.quotes[row];
    assert.ok(q&&q[0]<=epoch()*US);
    counts.ticker++;
    tickerSeen={source_second:epoch(),quote:q,mark:data.derivative_ticker[row],bar_time:bars.at(-1).Time,Last:bars.at(-1).Close};
    return {Last:tickerSeen.Last,Buy:q[2],Sell:q[3]};
  }
  function place(side,limit,size){
    assert.equal(size,QTY);
    const q=data.quotes[row];
    const depth=micro.book[epoch()-begin];
    assert.equal(depth[0],epoch());
    const [observed,exchangeTime]=depth[1];
    assert.ok(observed<=epoch()*US&&exchangeTime<=epoch()*US&&epoch()*US-observed<=2*US);
    assert.ok(q[0]<=epoch()*US&&q[2]<q[3]);
    assert.equal(limit,tickerSeen.quote[side>0?3:2]);
    const opening=direction==="buy"||direction==="sell";
    assert.equal(epoch()-tickerSeen.source_second,opening?1:0);
    const order={id:orders.length+1,time:epoch(),direction,side,limit,size,
      left:size,filled:0,fee:0,opening,quote:q,saved_ticker:tickerSeen,depth:depth[1],BBOmatch:depth[3]};
    orders.push(order);
    const exposure=sideFor(direction);
    const separatelyReserved=pending.filter(o=>o.left&&!o.opening&&sideFor(o.direction)===exposure);
    const closingReserved=separatelyReserved.reduce((sum,o)=>sum+o.left,0);
    if(!opening&&positionQty(exposure)-closingReserved<size){
      order.rejected="reduce-only quantity exceeds unreserved held side";
      rejections.push([order.id,order.rejected]);
      return null;
    }
    if(opening){
      const reserved=pending.filter(o=>o.left&&o.opening).reduce((sum,o)=>sum+o.left*FACE/o.limit,0);
      const margin=lots.long.concat(lots.short).reduce((sum,l)=>sum+l.qty*FACE/l.price,0);
      if(cash-margin-reserved<size*FACE/limit*(1+TAKER)){
        order.rejected="insufficient modeled one-times collateral";
        rejections.push([order.id,order.rejected]);
        return null;
      }
    }
    for(const [tick,visible] of depth[2][side>0?1:0]){
      const px=tick/10;
      if(side>0?px>limit:px<limit) break;
      const key=observed+":"+exchangeTime+":"+side+":"+tick;
      const taken=takerUsed.get(key)||0;
      const amount=Math.min(Math.max(visible-taken,0),order.left);
      if(amount){
        takerUsed.set(key,taken+amount);
        settle(order,amount,px,"taker",[observed,exchangeTime,tick,visible,taken],epoch()*US);
      }
      if(!order.left)break;
    }
    if(order.left) pending.push(order);
    return order.id;
  }
  const exchange={
    SetContractType(v){assert.equal(v,"swap");},
    GetAccount:()=>({Stocks:cash}),
    GetRecords(){counts.updates++;return bars.slice();},
    GetTicker:ticker,SetDirection(d){direction=d;},
    Buy:(...args)=>place(1,...args),Sell:(...args)=>place(-1,...args),
  };
  const scope={exchange,PD_LONG:LONG,PD_SHORT:SHORT,Sleep:sleep,LogStatus(){},
    TA:{MA(records,n){counts.MA++;assert.ok([10,20,30].includes(n));return ta.MA(records,n);}},
    ...job.author.args
  };
  let issue;
  try{
    vm.runInNewContext(job.source+"\nmain();",scope,{
      filename:"pinned-fmz-2490.js",timeout:40000,contextCodeGeneration:{strings:false,wasm:false}
    });
    throw Error("Source returned unexpectedly");
  }catch(e){
    if(e!==stop)issue=String(e);
  }
  mark();
  return {day,begin,end,finished_at:epoch(),lots,cash,counts,orders,issue,marks,fills,matched,rejections};
}

async function main(){
  await new Promise(r=>setTimeout(r,300));
  const raw=read("round23-2490-okx-swap-cold-start.json.gz");
  const job=JSON.parse(gunzipSync(raw));
  const bookRaw=read("2490-microstructure.json.gz");
  const book=JSON.parse(gunzipSync(bookRaw));
  assert.equal(book.base_sha256,sha(raw));
  assert.equal(sha(Buffer.from(job.source)),job.source_sha256);
  assert.deepEqual(job.author.args,{Amount:100});
  let marketCalls=0;
  global.__offlineProbe=()=>{marketCalls++;throw Error("Indicator worker does not need market network");};
  const ctx=Library.VCtx({start:"2021-06-01 02:30:00",end:"2021-06-01 07:30:00",
    period:"5m",basePeriod:"1m",exchanges:[{eid:"Futures_OKX",currency:"BTC_USD",balance:0,stocks:BALANCE}]});
  try{
    assert.equal(typeof ctx.scope.TA.MA,"function");
    const output={job_sha256:sha(raw),l2_sha256:sha(bookRaw),source_sha256:job.source_sha256,worker_sha256:sha(read("replay.cjs")),engine_sha256:sha(read("fmz-wasm-engine.cjs")),scopes:[]};
    for(const [day,tape] of Object.entries(job.scopes)) output.scopes.push(replay(day,tape,job,ctx.scope.TA,book.evidence[day]));
    assert.equal(marketCalls,0);
    fs.writeFileSync(path.join(__dirname,nativeProcess.argv[2]),gzipSync(JSON.stringify(output)+"\n"));
  }finally{ctx.Join();}
}
main().catch(e=>{
  fs.writeFileSync(path.join(__dirname,"2490-error.txt"),String(e.stack||e)+"\n");
  process.exitCode=1;
});
