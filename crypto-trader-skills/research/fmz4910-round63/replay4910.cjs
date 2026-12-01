'use strict';

const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {gunzipSync, gzipSync} = require('node:zlib');
const sha = raw => createHash('sha256').update(raw).digest('hex');

const START = 1.6, FACE_CENTS = 1000, LEVERAGE = 5;
const FEE = {maker:.0002,taker:.0005};
const DAY = 86_400_000, HALF = 1_800_000, VIEW_LAG=100;
class Stop extends Error {}
class NeedsDepth extends Error {
    constructor(info) { super('Insufficient staged depth'); this.info=info; }
}

function replay(input, latency, horizon) {
    const {begin,end,books,trades} = input;
    const BBO = row => (row[1][0][0]+row[2][0][0])/2;
    const markRange=books.reduce(([low,high],b)=>[Math.min(low,BBO(b)),Math.max(high,BBO(b))],[Infinity,0]);
    const stressRange=[markRange[0]*.95,markRange[1]*1.05];
    let at=begin, bi=0, ti=0, qi=0, book, sideCommand, wallet=START, fees=0, gross=0;
    let oid=0, cycle=0, totalRejected=0, minStress=Infinity, turnover=0, required=null;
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
            for(const extreme of [price*.95,price*1.05]){
                const v=basis(p.qty,extreme);
                const worst=p.cost/LEVERAGE+p.side*(p.cost-v)-.05*v;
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
        log.push(['order',at,o.id,side,Number(reduce),limit,num,book[0]]);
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

    function records(period){
        receive('GetRecords');
        const phase=period===DAY?horizon:0;
        const current=Math.floor((at-VIEW_LAG-phase)/period)*period+phase;
        const history=period===DAY?input.d1[String(phase)]:input.m30;
        const out=[];
        for(let i=period===DAY?5:20;i>0;i--){
            const t=current-i*period, [high,low]=history[String(t)];
            assert.ok(t+period<=at-VIEW_LAG);
            out.push({Time:t,High:high/100,Low:low/100});
        }
        const edge=BBO(book)/100;
        out.push({Time:current,High:edge,Low:edge});
        log.push(['records',at,period,current,Math.max(...out.slice(0,-1).map(x=>x.High)),
                  Math.min(...out.slice(0,-1).map(x=>x.Low))]);
        return out;
    }
    advance(begin);
    const ex=Object.freeze({
        SetContractType(type){ count('SetContractType'); assert.equal(type,'quarter'); return {InstrumentID:input.contract,VolumeMultiple:10,LotTick:1}; },
        SetMarginLevel(x){ count('SetMarginLevel'); assert.equal(x,LEVERAGE); },
        GetAccount(){ receive('GetAccount'); const result=getFunds(); log.push(['account',at,result]); return result; },
        GetPosition(){ receive('GetPosition'); const p=holdings(); log.push(['hold',at,p]);
            return p.map(x=>({Type:x.side===1?0:1,Amount:x.qty,Price:basis(x.qty,x.cost)/100})); },
        GetTicker(){
            receive('GetTicker');
            while(qi+1<books.length&&books[qi+1][0]<=at-VIEW_LAG)qi++;
            const tick=books[qi];
            assert.ok(tick[0]<=at-VIEW_LAG);
            log.push(['ticker',at,tick[0],tick[1][0][0],tick[2][0][0]]);
            return {Buy:tick[1][0][0]/100,Sell:tick[2][0][0]/100,Last:BBO(tick)/100};
        },
        GetRecords:records,
        GetOrders(){ receive('GetOrders'); const live=[...pending.values()]; log.push(['poll',at,live.map(o=>o.id)]);
            return live.map(o=>({Id:o.id,Type:o.side===1?0:1,Price:o.limit/100,Amount:o.left})); },
        CancelOrder(id){ receive('CancelOrder'); log.push(['source_cancel',at,id]); return pending.delete(id); },
        SetDirection(d){ count('SetDirection'); sideCommand=d; log.push(['direction',at,d]); },
        Buy(p,n){ return submit(1,p,n); },
        Sell(p,n){ return submit(-1,p,n); },
    });
    const host=vm.createContext({...input.arguments,exchange:ex,PERIOD_D1:DAY,PERIOD_M30:HALF,PD_SHORT:1,PD_LONG:0,
        _C:(api,...args)=>api(...args),Log(){},TA:{
            Highest(v,n,key){ assert.equal(key,'High'); return Math.max(...v.slice(-n-1,-1).map(x=>x.High)); },
            Lowest(v,n,key){ assert.equal(key,'Low'); return Math.min(...v.slice(-n-1,-1).map(x=>x.Low)); },
        },
        Sleep(ms){
            assert.equal(ms,10_000);
            trace.push([at,host.status,host.dhigh,host.dlow,host.mhigh,host.mlow]);
            advance(at+ms);
        },
    },{codeGeneration:{strings:false,wasm:false}});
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
    const raw=fs.readFileSync('input4910.json.gz');
    const data=JSON.parse(gunzipSync(raw));
    const deepRaw=fs.existsSync('deep4910.json')?fs.readFileSync('deep4910.json'):Buffer.from('{}');
    data.deep=JSON.parse(deepRaw);
    assert.equal(sha(data.source),data.provenance.source.body_sha256);
    const configs=[[100,57_600_000],[50,57_600_000],[200,57_600_000],[100,0]];
    const output={input_sha256:sha(raw),deep_input_sha256:sha(deepRaw),worker_sha256:sha(fs.readFileSync(__filename)),initial_eth:START,
        fee_rates:FEE,results:configs.map(([d,phase])=>replay(data,d,phase))};
    fs.writeFileSync(process.argv[2]||'receipt4910.json.gz',gzipSync(JSON.stringify(output)));
}catch(error){
    fs.writeFileSync('error4910.txt',String(error.stack||error));
    process.exitCode=1;
}
