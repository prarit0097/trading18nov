'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const crypto = require('node:crypto');
const vm = require('node:vm');
const symbol = process.argv[2];
const out = process.argv[3];
process.on('uncaughtException', e=>{
    fs.writeFileSync(out+'.error',String(e.stack??e)+'\n');
    process.exitCode=1;
});
const revision = 'late';
const identifier = process.argv[4];
const profile = process.argv[5] || 'cache';
assert(['cache','remote'].includes(profile));
assert(['BTCUSDT','ETHUSDT'].includes(symbol));
assert(['missing','hex','base36'].includes(identifier));
const metadata = JSON.parse(fs.readFileSync(fs.existsSync('inputs.json')?'inputs.json':'inputs-btc.json','utf8'));
const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const markdown = fs.readFileSync(revision+'.md','utf8');
assert.equal(digest(markdown), '39c29783036482360dccb096040c988c976e4c92ee83bc63d0a0bd413256fdda');
const source = markdown.match(/^``` javascript\r?\n([\s\S]+?)^```/m)[1];
const parameters = Object.fromEntries([...markdown.matchAll(/^\|(\w+)\|(true|false|-?\d+(?:\.\d+)?)\|/gm)]
    .map(([, name, value]) => [name, JSON.parse(value)]));
assert.equal(Object.keys(parameters).length,24);
const run = new vm.Script(source,{filename:revision+'-unchanged-345080.js'});
function table(suffix,width) {
    const b=fs.readFileSync(symbol+'-'+suffix+'.bin');
    assert.equal(digest(b),metadata.feeds[symbol][suffix].binary_sha256);
    assert.equal(b.length,width*8*metadata.feeds[symbol][suffix].rows);
    const a=new Float64Array(b.buffer,b.byteOffset,b.byteLength/8);
    function index(t, strictly) {
        let l=0,r=a.length/width;
        while (l<r) {
            const m=(l+r)>>>1;
            if (a[m*width] < t || (strictly && a[m*width]===t)) l=m+1;
            else r=m;
        }
        return l*width;
    }
    function row(i) { return i<0||i>=a.length ? null : Array.from(a.subarray(i,i+width)); }
    return {prior:t=>row(index(t,true)-width), next:t=>row(index(t,false)), row, index, width};
}
const quotes=table('quotes',6), prints=table('trades',6), marks=table('derivative_ticker',5);
const start=1659312060000000, end=1659398400000000;
const fundingEvents=metadata.funding[symbol].rows.map(r=>({t:Number(r.calc_time)*1000,rate:Number(r.last_funding_rate)}))
    .filter(r=>r.t>start&&r.t<=end);
const feeRate=0.0004, latency=100000, initial=500;
const orders=[],funding=[],logs=[],errors=[],io=[],directions=[];
const identifiers = new Set();
let generated = 0;
const store=new Map();
let time=start, units=0, entry=0, wallet=initial, gross=0, fees=0, fundingNet=0;
let marksPeak=initial, markedDD=0, maxQty=0, minAvailable=initial;
let fundingIndex=0, commands=0, candleReads=0, polls=0, slept=0;
let latestProfit=-Infinity, peakProfit=-Infinity, maxInit=0;
let contract='', lever=20, direction='', flat=false, exitReason='day boundary';
const boundary=new Error('PREDECLARED_HARNESS_BOUNDARY');
function mark(t=time) {
    const row=marks.prior(t);
    assert(row&&row[1]<=t&&row[0]<=t&&t-row[0]<5000000);
    return row;
}
const upnl=(t=time)=>units?(mark(t)[4]-entry)*(units/1000):0;
const markState=()=>{
    const equity=wallet+upnl();
    marksPeak=Math.max(marksPeak,equity);
    markedDD=Math.max(markedDD,marksPeak-equity);
    const reserved=units?mark()[4]*units/1000/lever:0;
    maxInit=Math.max(maxInit,reserved);
    minAvailable=Math.min(minAvailable,equity-reserved);
    maxQty=Math.max(maxQty,units/1000);
    if(units) {latestProfit=upnl();peakProfit=Math.max(peakProfit,latestProfit);}
};
function advance(t) {
    const stop=Math.min(t,end);
    while(fundingEvents[fundingIndex]?.t<=stop) {
        const e=fundingEvents[fundingIndex++];
        if (!units) continue;
        time=e.t;
        const m=mark();
        const credit=-(units/1000)*m[4]*e.rate;
        funding.push({time_us:time,mark:m,quantity:units/1000,rate:e.rate,credit});
        wallet+=credit;
        fundingNet+=credit;
        markState();
    }
    time=stop;
    if(time>=end) throw boundary;
}
function place(method,price,qty, request = null) {
    const from=time;
    const d=Math.round(1000*qty);
    const buy=method==='Buy';
    assert.equal(contract,'swap');
    assert.equal(price,-1);
    assert.equal(direction,buy?'buy':'closebuy');
    assert(d>0&&Math.abs(d-1000*qty)<1e-9);
    assert(buy||units>=d);
    const quote=quotes.next(time+latency);
    assert(quote&&quote[0]-time<=1000000&&quote[1]<=quote[0]);
    const tick=prints.prior(time), decisionMark=mark();
    assert(tick&&tick[1]<=time&&tick[0]<=time);
    const item={intent_us:from,direction,method,quantity:qty,position_before:units/1000,
        previous_print:tick,decision_mark:decisionMark,position_upnl_before:upnl(),
        wave_max_upnl: peakProfit===-Infinity?null:peakProfit, quote};
    advance(quote[0]);
    const fill=buy?quote[4]:quote[2], depth=buy?quote[5]:quote[3];
    assert(depth>=qty);
    const notional=qty*fill;
    assert(notional>=5);
    const fee=notional*feeRate;
    markState();
    let realized=0;
    if(buy) {
        assert(wallet+upnl()>=(notional+units/1000*mark()[4])/lever+fee);
        entry=(entry*units+fill*d)/(units+d);
        units+=d;
    } else {
        realized=qty*(fill-entry);
        units-=d;
        if(!units) entry=0;
    }
    wallet+=realized-fee;
    gross+=realized;
    fees+=fee;
    orders.push({...item,request,depth,price:fill,fee_usdt:fee,realized_gross_usdt:realized,
                 wallet_usdt:wallet,position_after:units/1000,entry_after:entry});
    markState();
    if(!units&&!buy) {flat=true;exitReason='source-defined full flat';}
    return [symbol,'offline-'+orders.length].join(',');
}
class Wall extends Date {
    constructor(...args) { super(...(args.length ? args : [Math.floor(time/1000)])); }
    static now() { return Math.floor(time/1000); }
}
const exchange={
    GetName:()=> 'Futures_Binance',
    GetCurrency:()=>symbol.replace('USDT','_USDT'),
    SetContractType:x=>{contract=x;},
    SetMarginLevel:x=>{lever=x;},
    SetDirection:x=>{direction=x;directions.push([time,x]);},
    GetOrders:()=>[],
    GetAccount(){
        if(profile==='remote') advance(time+200000);
        const pnl=upnl();
        return {Info:{totalWalletBalance:wallet.toFixed(8),totalUnrealizedProfit:pnl.toFixed(8),
            totalMarginBalance:(wallet+pnl).toFixed(8),positions:units?[{symbol,positionAmt:String(units/1000),
                positionSide:'LONG',entryPrice:String(entry),initialMargin:String(units/1000*mark()[4]/lever),
                leverage:String(lever),unrealizedProfit:String(pnl)}]:[]}};
    },
    GetPosition(){ if(profile==='remote') advance(time+200000); return units?[{Type:0,Amount:units/1000,Profit:upnl(),Price:entry}]:[]; },
    GetTicker(){
        if(profile==='remote') advance(time+100000);
        const p=prints.prior(time),q=quotes.prior(time);
        assert(p&&q&&p[1]<=time&&q[1]<=time);
        return {Last:p[3],Buy:q[2],Sell:q[4]};
    },
    GetRecords(){candleReads++;throw new Error('unexpected candle call');},
    IO(kind,method,path,body){
        io.push([time,kind,method,path]);
        if(kind==='api'&&method==='GET'&&path==='/fapi/v1/positionSide/dual') return {dualSidePosition:true};
        if(kind==='api'&&method==='GET'&&path==='/fapi/v1/exchangeInfo') return {symbols:[{symbol,quantityPrecision:3}]};
        if (kind==='api' && method==='POST' && path==='/fapi/v1/order') {
            const fields = new URLSearchParams(body);
            assert.deepEqual([...fields.keys()], ['symbol','side','positionSide','type','quantity','newClientOrderId']);
            const request = Object.fromEntries(fields);
            assert.equal(request.symbol,symbol);
            assert.equal(request.positionSide,'LONG');
            assert.equal(request.type,'MARKET');
            assert(['BUY','SELL'].includes(request.side));
            assert(/^[.A-Za-z0-9_:/-]{1,36}$/.test(request.newClientOrderId));
            assert.equal(request.newClientOrderId.split('_').at(-1).length,16);
            assert(!identifiers.has(request.newClientOrderId));
            identifiers.add(request.newClientOrderId);
            const buy = request.side==='BUY';
            direction=buy?'buy':'closebuy';
            place(buy?'Buy':'Sell', -1, Number(request.quantity), request);
            // Model the documented ACK fields independently of the fill ledger.
            return {symbol,side:request.side,positionSide:'LONG',origType:'MARKET',
                origQty:request.quantity,clientOrderId:request.newClientOrderId,status:'NEW'};
        }
        throw new Error('unauthorized fixture branch '+method+' '+path);
    },
    Buy:(price,amount)=>place('Buy',price,amount),
    Sell:(price,amount)=>place('Sell',price,amount),
};
const host={...parameters,exchange,exchanges:[exchange],Date:Wall,
    _C:(call,...args)=>call(...args),_D:()=>new Wall().toISOString(),
    _G:function(k,v){
        if(arguments.length===1) return store.has(k)?structuredClone(store.get(k)):null;
        store.set(k,structuredClone(v));
    },
    GetCommand(){commands++;return null;},
    LogStatus(){}, LogProfit(){},
    Log(...args){
        if(args[1]===boundary) return;
        if(args[1] instanceof Error || (typeof args[1]?.message==='string' && typeof args[1]?.name==='string')) {
            if(errors.length<20) errors.push([time,args[1].name,args[1].message,String(args[1].stack).split('\n')[1]?.trim()]);
            return;
        }
        if(logs.length<100) logs.push([time,...args]);
    },
    Sleep(ms){
        slept+=ms;
        if(identifier==='missing' && errors.filter(r=>r[2]==='uuid is not defined').length>=3) {
            exitReason='missing-helper control';
            throw boundary;
        }
        if(flat||time>=end) throw boundary;
        markState();
        if(ms===60) polls++;
        advance(time+ms*1000);
    },
};
if (identifier!=='missing') {
    host.uuid = function(length) {
        assert.equal(length,16);
        generated++;
        const suffix = identifier==='hex'
            ? generated.toString(16).padStart(16,'a')
            : generated.toString(36).padStart(16,'z');
        assert.equal(suffix.length,16);
        return suffix;
    }
}
const ctx=vm.createContext(host,{codeGeneration:{strings:false,wasm:false}});
const helper=fs.readFileSync('official-backtest.js','utf8');
assert.equal(digest(helper),'423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d');
function slice(a,b){const i=helper.indexOf(a), j=helper.indexOf(b,i+a.length);assert(i>=0&&j>i);return helper.slice(i,j);}
vm.runInContext(slice('var Std={_skip:', 'function init_pako()')+slice('function toNonExponential(', 'Module.process=new SandboxProcess')+
    ';var i={};'+slice('i._N=function(', ',i._C=function')+';var _N=i._N;',ctx,{timeout:1000});
assert.equal(vm.runInContext('_N(3.14159,3)',ctx),3.141);
run.runInContext(ctx,{timeout:1000});
let hostError=null;try{vm.runInContext('main()',ctx,{timeout:90000});}catch(e){if(e!==boundary) hostError=String(e.stack??e);}
const finalMark=mark();
markState();
const receipts={symbol,revision,profile,identifier,generated_identifiers:generated,markdown_sha256:digest(markdown),executable_sha256:digest(source),parameters,
    start_us:start,last_us:time,exitReason,host_latency_us:latency,fee_rate:feeRate,collateral:initial,
    polls,slept,commands,candleReads,errors,hostError,io,directions,orders,funding,logs,final_mark:finalMark,
    max_qty:maxQty,max_initial_margin:maxInit,min_available_margin:minAvailable,unrealized:upnl(),
    fees,net_funding:fundingNet,gross,net:(wallet-initial),wallet,position:units/1000,
    marked_drawdown:markedDD,peak_cycle_upnl:peakProfit===-Infinity?null:peakProfit,latestProfit};

assert(Math.abs(wallet-initial-(gross-fees+fundingNet))<1e-8);
fs.writeFileSync(out,JSON.stringify(receipts,null,2)+'\n');
