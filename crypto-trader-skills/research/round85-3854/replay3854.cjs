'use strict';
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const crypto = require('node:crypto');
process.on('uncaughtException', error=>{fs.writeFileSync('failure3854.json',JSON.stringify({message:String(error),stack:error.stack}));process.exitCode=1;});

const m = JSON.parse(fs.readFileSync('offline-market3854.json','utf8'));
const initial = m.cap_btc_cash_fixture;
const finish = Object.freeze({done:true});
const forms = [];
const requestOrders = [];
const rejections = [];
const profits = [];
let now = Math.ceil(Math.max(m.l25[0][0],m.trades[0][0])/500_000)*500_000;
let quoteCash = initial.quote_usdt;
let coins = initial.base_btc;
let polls = 0;
let lastCandle;
let maximumAge=0;

function latest(rows,at) {
    let a=0,b=rows.length;
    while (a<b) {
        const mid=(a+b)>>1;
        if (rows[mid][0]<=at) a=mid+1;
        else b=mid;
    }
    return a ? rows[a-1] : null;
}

function bbo(at) {
    const record=latest(m.l25,at);
    assert(record && record[0]<=at);
    const age=at-record[0];
    maximumAge=Math.max(maximumAge,age);
    return record;
}

function GetTicker() {
    const record=bbo(now);
    const p=latest(m.trades,now);
    assert(p && p[1]<=now);
    return {Sell:record[2][0][0],Buy:record[3][0][0],Last:p[4],witness:record[0]};
}

function GetRecords() {
    const trade=latest(m.trades,now);
    assert(trade && trade[1]<=now);
    const forming=Math.floor(trade[1]/(m.bar_ms*1000))*m.bar_ms;
    const n=(forming-m.candles[0].Time)/m.bar_ms;
    assert(Number.isInteger(n) && n>=60 && n<m.candles.length);
    const completed=m.candles.slice(n-62,n);
    assert(forming>completed.at(-1).Time);
    const direct=trade[4];
    lastCandle={forming,completed:m.candles[n-1],prior:m.candles[n-2],lastKnownPrint:trade};
    return [...completed,{Time:forming,Open:direct,High:direct,Low:direct,Close:direct,Volume:0}];
}

function fill(side,limit,quantity,ticker) {
    const placed=now;
    const sampled=bbo(placed);
    const buy=side==='BUY';
    assert.equal(ticker.witness,sampled[0]);
    assert(Math.abs(limit-(buy ? ticker.Sell+.1 : ticker.Buy-.1))<.000101);
    if (placed-sampled[0]>2_000_000) throw new Error('Request depth older than 2s');
    now+=initial.order_latency_us;
    if (Math.abs(limit*100-Math.round(limit*100))>1e-7) {
        rejections.push({side,limit,quantity,placed_us:placed,ack_us:now,reason:'modeled 0.01 quote increment rejected'});
        return null;
    }
    const depth=bbo(now);
    if (now-depth[0]>2_000_000) throw new Error('Arrival depth older than 2s');
    const source=buy ? depth[2] : depth[3];
    const valid=source.filter(([p])=> buy ? p<=limit : p>=limit);
    let left=quantity;
    let cash=0;
    const fills=[];
    for (const [price,available] of valid) {
        const amount=Math.min(available,left);
        cash+=amount*price;
        fills.push({price,available,amount});
        left-=amount;
        if (left<1e-10) break;
    }
    if (left>1e-10) throw new Error(JSON.stringify({reason:'Insufficient causal marketable depth. Residual matching unverified.',
        side,requested:quantity,unfilled:left,limit,placed,view:depth[0],fills}));
    const fee=initial.fee*(buy ? quantity : cash);
    if (buy) {
        assert(quoteCash>=cash);
        quoteCash-=cash;
        coins+=quantity-fee;
    } else {
        assert(coins>=quantity-1e-10);
        quoteCash+=cash-fee;
        coins-=quantity;
    }
    requestOrders.push({id:requestOrders.length+1,side,placed_us:placed,arrival_us:now,
        quote_received_us:sampled[0],depth_received_us:depth[0],limit,quantity,
        weighted_price:cash/quantity,gross_cash:cash,
        fee,fee_currency:buy ? 'BTC' : 'USDT',depth_fills:fills,
        resulting_quote:quoteCash,resulting_base:coins,signal:lastCandle});
    return requestOrders.length;
}

const trading = {
    GetTicker,GetRecords,
    GetCurrency:()=> 'BTC_USDT',
    GetName:()=> 'Binance',
    GetLabel:()=> 'historical-spot',
    GetOrders:()=>[],
    GetAccount:()=>({Stocks:coins,Balance:quoteCash,FrozenStocks:0,FrozenBalance:0}),
    Buy:(...args)=>fill('BUY',...args),
    Sell:(...args)=>fill('SELL',...args),
    CancelOrder:()=>assert.fail('Unmodeled open residual order'),
};
class ReplayDate extends Date {
    constructor(...xs) { if (xs.length) super(...xs); else super(Math.floor(now/1000)); }
    static now() { return Math.floor(now/1000); }
}
const chart={reset:()=>undefined,update:()=>undefined,add:()=>undefined};
const host={
    ...m.std_defs,
    ...{exchange:trading,exchanges:[trading],Date:ReplayDate},
    ORDER_TYPE_BUY:0,ORDER_TYPE_SELL:1,
    _C:f=>f(),
    _D:()=>new Date(Math.floor(now/1000)).toISOString(),
    _N:(v,n=0)=>Math.trunc(v*10**n)/10**n,
    _:{each:(a,f)=>a.forEach(f)},
    $:{},Chart:()=>chart,
    Log:()=>undefined,LogStatus:()=>undefined,LogProfit:(cash)=>profits.push({cash,now}),
    LogReset:()=>undefined,
    GetCommand:()=>null,
    Sleep: ms=>{
        assert(ms===1000 || ms===500);
        polls++;
        if (profits.length && requestOrders.length>1 && Math.abs(coins-initial.base_btc)<1e-10) throw finish;
        now+=ms*1000;
        if (now>=m.scope_end_us) throw new Error('Six-hour predefined scope exhausted');
    }
};

const context=vm.createContext(host,{codeGeneration:{strings:false,wasm:false}});
const numeric=fs.readFileSync('official-backtest.js','utf8');
const expectedNumeric='423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d';
assert.equal(crypto.createHash('sha256').update(numeric).digest('hex'),expectedNumeric);
function copied(begin,end) {
    const start=numeric.indexOf(begin);
    const stop=numeric.indexOf(end,start+begin.length);
    assert(start>=0 && stop>start);
    return numeric.slice(start,stop);
}
const mathHelpers=copied('var Std={_skip:', 'function init_pako()');
const exponentHelper=copied('function toNonExponential(', 'Module.process=new SandboxProcess');
const truncateHelper=copied('i._N=function(', ',i._C=function');
vm.runInContext(mathHelpers+exponentHelper+';var i={};'+truncateHelper+';var _N=i._N;',
    context,{filename:'pinned-official-numeric-extract',timeout:1000});
const mathProbe=vm.runInContext('[_N(4119.15-.1,4), _N(3.1415,2), TA.MA([{Close:1},{Close:2},{Close:3}],2)[2]]',context,{timeout:1000});
assert.deepEqual(Array.from(mathProbe),[4119.05,3.14,2.5]);
for (const file of ['plot-source.js','framework-source.js','fmz3854-source.js']) {
    const text=fs.readFileSync(file,'utf8');
    assert.equal(crypto.createHash('sha256').update(text).digest('hex'),m.publisher_program_digests[file]);
    vm.runInContext(text,context,{filename:file,timeout:1_000});
}
const nativeTaskCmd=context.$.TaskCmd;
context.$.TaskCmd=(type,qty,...xs)=>{
    const msg=nativeTaskCmd(type,qty,...xs);
    if (type!==0) {
        const v={type,qty:msg.amount,now,coin:coins,forming:lastCandle.forming,closed:lastCandle.completed.Time};
        if (forms.at(-1)?.forming!==v.forming || forms.at(-1)?.type!==type) forms.push(v);
    }
    return msg;
};
let boundary=false;
try {
    vm.runInContext('main()',context,{timeout:25_000});
} catch (e) {
    if (e!==finish) throw e;
    boundary=true;
}
assert(boundary);
assert.equal(requestOrders.length,2);
assert.deepEqual(requestOrders.map(x=>x.side),['BUY','SELL']);
assert.equal(profits.length,1);
assert(Math.abs(coins-initial.base_btc)<1e-10);
const task=vm.runInContext('Tasks[0]',context,{timeout:1_000});
assert.equal(task.STATE,11);
const receipt={requestOrders,rejections,profits,task:{state:task.STATE,remaining:task.NowPositionInfo.amount},
    numeric_engine:{source_sha256:expectedNumeric,precision_and_ma_probe:mathProbe},start:initial,ending:{quoteCash,coins},native_signal_commands:forms,sleep_calls:polls,max_observation_age_us:maximumAge};
fs.writeFileSync(process.argv[2],JSON.stringify(receipt,null,2)+'\n');
