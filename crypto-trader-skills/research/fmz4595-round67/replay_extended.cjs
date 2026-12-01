'use strict';

const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {gunzipSync, gzipSync} = require('node:zlib');
const sha = raw => createHash('sha256').update(raw).digest('hex');

const START = .1, FACE_CENTS = 1000, LEVERAGE = 10;
const FEE = {maker:.0002,taker:.0005};
const DAY=86_400_000, HOUR=3_600_000, MINUTE=60_000, VIEW_LAG=100;
class Stop extends Error {}
class NeedsDepth extends Error {
    constructor(info) { super('Insufficient staged depth'); this.info=info; }
}

function replay(input, latency, horizon) {
    const {begin,end,books,trades} = input;
    const BBO = row => (row[1][0][0]+row[2][0][0])/2;
    const markRange=books.reduce(([low,high],b)=>[Math.min(low,BBO(b)),Math.max(high,BBO(b))],[Infinity,0]);
    const stressRange=[markRange[0]*.99,markRange[1]*1.01];
    let at=begin, bi=0, ti=0, qi=0, book, sideCommand, wallet=START, fees=0, gross=0;
    let lastTicker; let oid=0, cycle=0, totalRejected=0, minStress=Infinity, turnover=0, required=null;
    const pending=new Map(), held=new Map(), closed=[], hits=[], log=[], trace=[], counts={};
    let ddGross=0, ddNet=0, peakGross=START, peakNet=START, consumed=new Map(), consumedTime=-1;
    const count=tag=>counts[tag]=(counts[tag]||0)+1;

    function basis(size,p) { return size*FACE_CENTS/p; }
    function holdings() {
        return [...held.values()].sort((a,b)=>b.side-a.side).map(v=>({...v}));
    }
    function calculate(mark){
        let margin=0, marking=0;
        for(const p of held.values()){
            margin+=p.cost/LEVERAGE;
            marking+=p.side*(p.cost-basis(p.qty,mark));
        }
        return [margin,marking];
    }
    function risk() {
        if(!book||at<begin)return;
        const price=BBO(book), [m,pnl]=calculate(price);
        const feeFree=START+gross+pnl, net=wallet+pnl;
        peakGross=Math.max(peakGross,feeFree); peakNet=Math.max(peakNet,net);
        ddGross=Math.max(ddGross,peakGross-feeFree); ddNet=Math.max(ddNet,peakNet-net);
        for(const p of held.values()){
            for(const extreme of [price*.99,price*1.01]){
                const v=basis(p.qty,extreme);
                const worst=p.cost/LEVERAGE+p.side*(p.cost-v)-.0075*v;
                minStress=Math.min(minStress,worst/p.cost);
                assert.ok(worst>0,`Pointwise isolated margin stress bound failed at ${at} for ${p.side} ${p.qty} @ ${p.qty*FACE_CENTS/p.cost} and ${price}`);
            }
        }
    }
    function getFunds(){
        const mark=BBO(book);
        const [positionInitial,pnl]=calculate(mark);
        let orderInitial=0;
        for(const order of pending.values())if(!order.reduce)orderInitial+=basis(order.left,order.limit)*(1/LEVERAGE+FEE.taker);
        const available=wallet-positionInitial-orderInitial;
        return {Stocks:Math.max(0,available),FrozenStocks:orderInitial,Balance:0,Equity:wallet+pnl,UPnL:pnl};
    }
    function orderly(a,b){ return a.side*(b.limit-a.limit)||a.id-b.id; }

    function prune(positionSide, cause){
        const reductions=[...pending.values()].filter(o=>o.reduce&&o.side===-positionSide).sort(orderly);
        let capacity=held.get(positionSide)?.qty||0;
        for(const o of reductions){
            const now=Math.min(capacity,o.left);
            capacity-=now;
            if(now===o.left)continue;
            log.push(['reduce_prune',at,o.id,o.left,now,cause]);
            o.left=now;
            if(!now)pending.delete(o.id);
        }
    }

    function fill(o,n,price,label,witness) {
        assert.ok(n>0&&n<=o.left&&o.side*(price-o.limit)<=0);
        const side=o.reduce?-o.side:o.side;
        const exposure=basis(n,price), fee=FEE[label]*exposure;
        let p=held.get(side), realized=0;
        if(o.reduce){
            assert.ok(p&&n<=p.qty);
            const allocation=p.cost*n/p.qty;
            realized=side*(allocation-exposure);
            p.qty-=n;
            p.cost-=allocation;
            p.exits+=n;
            p.gross+=realized;
            p.fees+=fee;
        }else if(p){
            p.qty+=n; p.cost+=exposure; p.entries+=n; p.fees+=fee;
        }else{
            p={id:++cycle,side,qty:n,cost:exposure,entries:n,exits:0,gross:0,fees:fee,opened:at};
            held.set(side,p);
        }
        turnover+=n;
        wallet+=realized-fee; gross+=realized; fees+=fee;
        o.left-=n;
        if(!o.left)pending.delete(o.id);
        log.push(['fill',at,o.id,o.side,o.reduce,n,price,label,witness,fee,realized,p.id]);
        if(!p.qty){
            closed.push({...p,closed:at});
            held.delete(side);
        }
        if(o.reduce)prune(side,'position_reduced');
        risk();
    }
    function onTrade(t){
        if(!pending.size)return;
        let cap=t[4];
        const side=t[2]===1?-1:1;
        const eligible=[...pending.values()].filter(o=>o.side===side&&t[0]>o.arrival&&side*(t[3]-o.limit)<0).sort(orderly);
        for(const o of eligible){
            if(!pending.has(o.id)) continue;
            const moved=Math.min(o.left,cap);
            fill(o,moved,o.limit,'maker',t);
            cap-=moved;
            if(!cap)break;
        }
    }
    function advance(to){
        const until=Math.min(to,end-1);
        while(true){
            const bt=books[bi]?.[0]??Infinity, tt=trades[ti]?.[0]??Infinity;
            at=Math.min(bt,tt);
            if(at>until)break;
            if(bt<=tt){
                book=books[bi++];
                if(held.size)risk();
            }else onTrade(trades[ti++]);
        }
        at=until;
        assert.ok(book&&book[0]<=at);
        if(to>=end)throw new Stop();
    }
    function receive(name){ count(name); advance(at+latency); }

    function submit(side,price,num){
        receive(side===1?'Buy':'Sell');
        const limit=Math.round(price*100), reduce=sideCommand.startsWith('close');
        assert.equal(side,sideCommand==='buy'||sideCommand==='closesell'?1:-1);
        assert.ok(Number.isSafeInteger(num)&&num>=0&&Math.abs(price-limit/100)<1e-9);
        const current=held.get(-side)?.qty||0;
        const need=basis(num,limit)*(1/LEVERAGE+FEE.taker);
        const reason=!num?'zero_contracts':reduce&&!current?'nothing_to_reduce':!reduce&&need>getFunds().Stocks?'insufficient_coin_margin':null;
        if(reason){
            totalRejected++;
            log.push(['reject',at,side,Number(reduce),limit,num,reason]);
            return null;
        }
        const o={id:++oid,side,reduce:Number(reduce),limit,left:num,arrival:at};
        pending.set(o.id,o);
        log.push(['order',at,o.id,side,Number(reduce),limit,num,book[0],lastTicker]);
        if(reduce)prune(-side,'close_submit');
        if(!pending.has(o.id))return o.id;
        const crossing=input.deep[String(at)]||book;
        assert.ok(crossing[0]<=at&&BBO(crossing)===BBO(book));
        if(crossing[0]!==consumedTime){ consumedTime=crossing[0]; consumed=new Map(); }
        const levels=crossing[side===1?2:1];
        let crossings=0;
        for(let i=0;i<levels.length&&o.left;i++){
            const [p,q]=levels[i];
            if(side*(p-limit)>0)break;
            const tag=`${side}:${p}`, used=consumed.get(tag)||0;
            const take=Math.min(o.left,q-used);
            crossings++;
            if(take>0){
                consumed.set(tag,used+take);
                fill(o,take,p,'taker',[crossing[0],i,used,q]);
            }
        }
        if(o.left&&crossings===levels.length){
            assert.ok(crossing===book,'Insufficient crossing quote even on the complete archive');
            throw new NeedsDepth([at,side,limit,o.left]);
        }
        return o.id;
    }


    function add(bar,row) {
        if(!bar) return [...row];
        bar[1]=Math.max(bar[1],row[1]);
        bar[2]=Math.min(bar[2],row[2]);
        bar[3]=row[3];
        bar[4]+=row[4];
        return bar;
    }
    function build(period){
        const phase=period===DAY?horizon:0;
        const history=new Map(), beforeMinute=new Map();
        let start=-1, bar=null, n=0;
        for(const [t,row] of input.minutes){
            const key=Math.floor((t-phase)/period)*period+phase;
            if(start!==key){
                if(n===period/MINUTE)history.set(start,bar);
                start=key; bar=null; n=0;
            }
            if(t>=begin-HOUR&&t<=end)beforeMinute.set(t,bar?[...bar]:null);
            bar=add(bar,row); n++;
        }
        if(n===period/MINUTE)history.set(start,bar);
        return {history,beforeMinute,phase};
    }
    const views=new Map([[DAY,build(DAY)],[HOUR,build(HOUR)]]);
    function cutoffTrade(t) {
        let lo=0, hi=trades.length;
        while(lo<hi) {
            const m=(lo+hi)>>1;
            if(trades[m][0]<=t)lo=m+1;
            else hi=m;
        }
        return lo-1;
    }
    function barRecord(t,row) {
        assert.ok(row);
        const [o,h,l,c,v]=row;
        return {Time:t,Open:o/100,High:h/100,Low:l/100,Close:c/100,Volume:v};
    }
    function records(period){
        receive('GetRecords');
        const edge=at-VIEW_LAG;
        const {history,beforeMinute,phase}=views.get(period);
        const current=Math.floor((edge-phase)/period)*period+phase;
        const minute=Math.floor(edge/MINUTE)*MINUTE;
        const past=[];
        const numBars=period===DAY?42:200;
        for(let i=numBars;i>0;i--){
            const t=current-i*period, row=history.get(t);
            if(row) past.push(barRecord(t,row));
        }
        assert.ok(past.length>30);
        assert.ok(beforeMinute.has(minute));
        let partial=beforeMinute.get(minute);
        partial=partial?[...partial]:null;
        const latest=cutoffTrade(edge);
        assert.ok(latest>=0);
        for(let i=cutoffTrade(minute-1)+1;i<=latest;i++){
            const t=trades[i];
            partial=add(partial,[t[3],t[3],t[3],t[3],t[4]]);
        }
        if(!partial){
            const px=trades[latest][3];
            partial=[px,px,px,px,0];
        }
        past.push(barRecord(current,partial));
        return past;
    }

    advance(begin);
    const ex=Object.freeze({
        GetName(){return 'Futures_OKCoin';}, GetCurrency(){return 'ETH_USD';}, SetRate(r){assert.equal(r,1);},
        SetContractType(type){ count('SetContractType'); assert.equal(type,'quarter'); return {InstrumentID:input.contract,VolumeMultiple:10,LotTick:1}; },
        SetMarginLevel(x){ count('SetMarginLevel'); assert.equal(x,LEVERAGE); },
        GetAccount(){ receive('GetAccount'); const result=getFunds();  return result; },
        GetPosition(){ receive('GetPosition'); const p=holdings();
            return p.map(x=>({Type:x.side===1?0:1,Amount:x.qty,Price:basis(x.qty,x.cost)/100})); },
        GetTicker(){
            receive('GetTicker');
            while(qi+1<books.length&&books[qi+1][0]<=at-VIEW_LAG)qi++;
            const tick=books[qi];
            assert.ok(tick[0]<=at-VIEW_LAG);
            lastTicker=[at,tick[0],tick[1][0][0],tick[2][0][0]];
            const trade=trades[cutoffTrade(at-VIEW_LAG)]; assert.ok(trade); return {Buy:tick[1][0][0]/100,Sell:tick[2][0][0]/100,Last:trade[3]/100};
        },
        GetRecords:period=>records(period*1000),
        GetOrders(){ receive('GetOrders'); const live=[...pending.values()]; log.push(['poll',at,live.map(o=>o.id)]);
            return live.map(o=>({Id:o.id,Type:o.side===1?0:1,Price:o.limit/100,Amount:o.left})); },
        CancelOrder(id){ receive('CancelOrder'); log.push(['source_cancel',at,id]); return pending.delete(id); },
        SetDirection(d){ count('SetDirection'); sideCommand=d; log.push(['direction',at,d]); },
        Buy(p,n){ return submit(1,p,n); },
        Sell(p,n){ return submit(-1,p,n); },
    });

    const host=vm.createContext({...input.arguments,exchange:ex,PERIOD_D1:86400,PERIOD_H1:3600,PERIOD_M30:1800,
        PERIOD_M15:900,PERIOD_M5:300,PERIOD_M1:60,PD_SHORT:1,PD_LONG:0,
        _N:(x,n)=>Math.trunc(x*10**n)/10**n,
        _C:(api,...args)=>api(...args),
        Log(...args){if(typeof args[0]==='string'&&(args[0].includes("入场")||args[0].includes("离场")||args[0].includes("止损")))log.push(['strategy_log',at,args]);},
        Sleep(ms){
            assert.ok(ms===1000||ms===2000);
            if(trace.at(-1)?.[1]!==host.CmiVal||trace.at(-1)?.[3]!==held.size) trace.push([at,host.CmiVal,host.LastBarTime,held.size,host.TrendTreadInfo.AdmissionBasePrice,host.TrendTreadInfo.LadderIndex,Array.isArray(host.Trend_ATR)?host.Trend_ATR.at(-1):null]);
            advance(at+ms);
        },
    },{codeGeneration:{strings:false,wasm:false}});
    vm.runInContext(input.ta,host,{timeout:1000});

    try {
        vm.runInContext(input.source,host,{timeout:120_000});
        vm.runInContext('main();',host,{timeout:120_000});
        throw new Error('Source main returned');
    }catch(error){
        if(error instanceof NeedsDepth)required=error.info;
        else if(!(error instanceof Stop))throw error;
    }
    const [used,unrealized]=calculate(BBO(book));
    return {latency_ms:latency,day_phase_ms:horizon,required,counts,closed,events:log,regimes:trace,terminal:{at,wallet,gross,fees,
        marked_gross:gross+unrealized,marked_net:wallet-START+unrealized,dd_gross:ddGross,dd_net:ddNet,
        position:holdings(),pending:[...pending.values()],minStress,turnover,totalRejected,markRange,stressRange,used}};
}

try {
    const raw=fs.readFileSync('input4595-compact.json.gz');
    const data=JSON.parse(gunzipSync(raw));
    const deepRaw=fs.existsSync('deep4595.json')?fs.readFileSync('deep4595.json'):Buffer.from('{}');
    data.deep=JSON.parse(deepRaw);
    assert.equal(sha(data.source),data.provenance.source.body_sha256);
    const configs=[[100,57_600_000]];
    const output={input_sha256:sha(raw),deep_input_sha256:sha(deepRaw),worker_sha256:sha(fs.readFileSync(__filename)),initial_eth:START,
        fee_rates:FEE,results:configs.map(([d,phase])=>replay(data,d,phase))};
    fs.writeFileSync(process.argv[2]||'receipt4595.json.gz',gzipSync(JSON.stringify(output)));
}catch(error){
    fs.writeFileSync('error4595-extended.txt',String(error.stack||error));
    process.exitCode=1;
}
