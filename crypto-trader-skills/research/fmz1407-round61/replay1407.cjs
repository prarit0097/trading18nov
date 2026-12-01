'use strict';

const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {gzipSync, gunzipSync} = require('node:zlib');
const sha = buffer => createHash('sha256').update(buffer).digest('hex');

const CASH = 1_000, VALUE = 10_000;
const FEES = {maker:.0002,taker:.0005};
const N = (x, d=4) => Math.trunc(x*10**d + Math.sign(x)*1e-8)/10**d;
const MIN = 60_000_000, DAY = 86_400_000_000;
class Stop extends Error {}

function replay(input, delay) {
    const {begin,end,day} = input;
    const surfaces = ['marks','books','quotes','trades'].map(key=>input[key]);
    const cursor = [0,0,0,0];
    let at=day, mark=null, book=null, quote=null, trade=null, minute=null, daily=null;
    let cash=CASH, gross=0, fees=0, leverage=100, direction=null, position=null, seq=0, cohort=0;
    let investedPeak=0, excessLower=Infinity, navLower=Infinity, actualReservePeak=0;
    const markLimits = input.marks.reduce(([low,high],item)=>[Math.min(low,item[3]),Math.max(high,item[3])],[Infinity,0]);
    const journal=[], closed=[], history=new Map(), open=new Map(), counts={}, globals=new Map();
    const dateLog=[], riskSeries={grossPeak:CASH,netPeak:CASH,grossDD:0,netDD:0};
    let consumptionKey=null, consumed=new Map();
    const count = api => counts[api]=(counts[api]||0)+1;

    function marketValue(price,size) { return price*size/VALUE; }

    function unrealized(p) {
        return position ? (p*10-position.price)*position.side*position.size/VALUE : 0;
    }

    function refreshRisk() {
        if (at<begin || !mark) return;
        const p=mark[3], pnl=unrealized(p), net=cash+pnl, beforeFees=CASH+gross+pnl;
        riskSeries.grossPeak=Math.max(riskSeries.grossPeak,beforeFees);
        riskSeries.netPeak=Math.max(riskSeries.netPeak,net);
        riskSeries.grossDD=Math.max(riskSeries.grossDD,riskSeries.grossPeak-beforeFees);
        riskSeries.netDD=Math.max(riskSeries.netDD,riskSeries.netPeak-net);
        let opening=0, prospectiveFees=0;
        for (const o of open.values()) if (!o.reduce) {
            const notional=marketValue(o.limit||markLimits[1]*10,o.remaining);
            opening+=notional;
            prospectiveFees+=notional*FEES.taker;
        }
        const current=position ? p*position.size/1000 : 0;
        const worstMarkNotional=position ? markLimits[1]*position.size/1000 : 0;
        const lower=cash+Math.min(unrealized(markLimits[0]),unrealized(markLimits[1]));
        const fullGross=worstMarkNotional+opening;
        investedPeak=Math.max(investedPeak,fullGross);
        navLower=Math.min(navLower,lower);
        excessLower=Math.min(excessLower,lower-fullGross-prospectiveFees);
        actualReservePeak=Math.max(actualReservePeak,(current+opening)/leverage+prospectiveFees);
        assert.ok(lower-fullGross-prospectiveFees>0,'100% gross notional cross margin bound failed');
    }

    function closedBalance(price) {
        const held=position ? mark[3]*position.size/1000 : 0;
        let opening=0;
        for (const o of open.values()) if (!o.reduce) opening+=marketValue(o.limit,o.remaining);
        return cash+unrealized(price)-(held+opening)/leverage-opening*FEES.taker;
    }

    function settle(o,q,p,kind,proof) {
        assert.ok(q>0&&q<=o.remaining&&(!o.limit||o.side*(p-o.limit)<=0));
        const fee=marketValue(p,q)*FEES[kind];
        let realized=0;
        if (o.reduce) {
            assert.ok(position&&position.side===-o.side&&q<=position.size);
            realized=(p-position.price)*position.side*q/VALUE;
            position.size-=q;
            position.out+=q;
            position.pnl+=realized;
            position.fees+=fee;
        } else if (position) {
            assert.equal(position.side,o.side);
            position.price=(position.price*position.size+p*q)/(position.size+q);
            position.size+=q;
            position.in+=q;
            position.fees+=fee;
        } else {
            position={id:++cohort,side:o.side,size:q,price:p,in:q,out:0,pnl:0,fees:fee,opened_at:at};
        }
        o.remaining-=q;
        o.matched+=q;
        o.cost+=p*q;
        if (!o.remaining) { o.status=1; open.delete(o.id); }
        cash+=realized-fee;
        gross+=realized;
        fees+=fee;
        journal.push(['fill',at,o.id,o.side,o.reduce,p,q,kind,proof,fee,realized,position.id]);
        if (!position.size) {
            closed.push({...position,closed_at:at});
            position=null;
        }
        refreshRisk();
    }

    function observeTrade(row) {
        trade=row;
        const p=row[5], bucket=Math.floor(row[1]/MIN)*MIN;
        if (!minute||bucket!==minute[0]) minute=[bucket,p,p];
        else { minute[1]=Math.max(minute[1],p); minute[2]=Math.min(minute[2],p); }
        if (!daily) daily=[day,p,p];
        else { daily[1]=Math.max(daily[1],p); daily[2]=Math.min(daily[2],p); }
        let left=row[6];
        const side = row[4]===1 ? -1 : 1;
        const unfilled=[...open.values()].filter(o=>o.side===side&&row[1]>o.posted&&side*(p-o.limit)<0);
        unfilled.sort((a,b)=>side*(b.limit-a.limit)||a.id-b.id);
        for (const o of unfilled) {
            const q=Math.min(left,o.remaining);
            settle(o,q,o.limit,'maker',row);
            left-=q;
            if (!left) break;
        }
    }

    function advance(target) {
        const stop=Math.min(target,end-1);
        while (true) {
            const next=surfaces.map((rows,k)=>rows[cursor[k]]?.[0]??Infinity);
            const time=Math.min(...next);
            if (time>stop) break;
            const k=next.indexOf(time), row=surfaces[k][cursor[k]++];
            at=time;
            if (k===0) { mark=row; refreshRisk(); }
            else if (k===1) book=row;
            else if (k===2) quote=row;
            else observeTrade(row);
        }
        at=stop;
        if (target>=end) throw new Stop();
    }

    function receive(name) { count(name); advance(at+delay); }

    function order(side,rawPrice,rawQty) {
        receive(side===1?'Buy':'Sell');
        const reduce=direction==='closebuy'||direction==='closesell';
        assert.equal(side,direction==='buy'||direction==='closesell'?1:-1);
        const crossed=rawPrice===-1;
        const cents=crossed?0:Math.trunc(rawPrice*100+1e-8);
        const qty=Math.trunc(rawQty*1000+1e-8);
        const boundMark=mark[3], worst=qty*(crossed?boundMark:cents/100)/1000;
        assert.ok(qty>0&&worst>5);
        const alreadyReserved=[...open.values()].filter(o=>o.reduce&&o.side===side).reduce((a,o)=>a+o.remaining,0);
        const reason = cents%10?'off_exchange_tick_after_fmz_precision':
            reduce&&(!position||position.side!==-side||qty+alreadyReserved>position.size)?'reduce_only_quantity':
            !reduce&&position&&position.side!==side?'opposite_open_side':
            !reduce&&closedBalance(boundMark)<worst/leverage*(1+FEES.taker)?'insufficient_cross_margin':null;
        if (reason) {
            journal.push(['reject',at,side,Number(reduce),rawPrice,rawQty,cents,qty,reason]);
            return null;
        }
        const o={id:++seq,side,reduce:Number(reduce),limit:cents/10,remaining:qty,posted:at,matched:0,cost:0,status:0};
        const selected=book[0]>=quote[0]?book:quote;
        const witness=selected.slice(0,3);
        const levels=selected[3];
        assert.ok(witness[0]<=at);
        const key=witness.join(':');
        if (key!==consumptionKey) { consumptionKey=key; consumed=new Map(); }
        history.set(o.id,o);
        open.set(o.id,o);
        journal.push(['order',at,o.id,side,Number(reduce),cents/10,qty,witness,rawPrice,rawQty]);
        let eligible=0;
        for (let k=side===1?0:2;k<levels.length&&o.remaining;k+=4) {
            const p=levels[k]/10;
            if (!crossed&&side*(p-o.limit)>0) break;
            assert.ok(at-witness[1]<=2_000_000,'Crossed book observation too old');
            eligible++;
            const label=`${side}:${p}`, used=consumed.get(label)||0;
            const q=Math.min(o.remaining,levels[k+1]-used);
            if (q>0) {
                consumed.set(label,used+q);
                settle(o,q,p,'taker',[...witness,k,used]);
            }
        }
        assert.ok(!o.remaining||(!crossed&&eligible<levels.length/4),'Unknown additional immediate fill depth');
        refreshRisk();
        return o.id;
    }

    advance(begin);
    assert.ok(trade&&book&&quote&&mark&&daily);
    refreshRisk();
    const exchange=Object.freeze({
        SetContractType(x){ count('SetContractType'); assert.equal(x,'swap'); },
        SetPrecision(p,q){ count('SetPrecision'); assert.deepEqual([p,q],[2,3]); },
        SetMarginLevel(x){ receive('SetMarginLevel'); assert.equal(x,100); leverage=x; },
        SetDirection(x){ count('SetDirection'); direction=x; journal.push(['direction',at,x]); },
        GetAccount(){
            receive('GetAccount');
            const available=closedBalance(mark[3]);
            journal.push(['account',at,available,cash,mark]);
            return {Balance:available,Stocks:0,Info:{assets:[{asset:'BUSD',walletBalance:'0'},
                {asset:'USDT',walletBalance:String(cash)}]}};
        },
        GetTicker(){ receive('GetTicker'); journal.push(['ticker',at,trade]); return {Last:trade[5]/10}; },
        GetPosition(){
            receive('GetPosition');
            journal.push(['position',at,position?{...position}:null]);
            return position?[{Amount:position.size/1000,Price:position.price/10,Type:position.side===1?0:1}]:[];
        },
        GetRecords(interval){
            receive('GetRecords');
            assert.ok(interval===60||interval===86400);
            const effective=interval===60?minute:daily;
            journal.push(['records',at,interval,effective.slice()]);
            const result=interval===60?[]:input.daily_warmup.map(([,High,Low])=>({High:High/10,Low:Low/10}));
            return [...result,{High:effective[1]/10,Low:effective[2]/10}];
        },
        Buy(p,q){ return order(1,p,q); },
        Sell(p,q){ return order(-1,p,q); },
        GetOrder(id){
            receive('GetOrder');
            const o=history.get(id);
            const report=o?{Status:o.status,AvgPrice:o.matched?o.cost/o.matched/10:0}:null;
            journal.push(['status',at,id??null,report]);
            return report;
        },
        CancelOrder(id){
            receive('CancelOrder');
            const cancelled=open.delete(id);
            if (cancelled) history.get(id).status=2;
            journal.push(['cancel',at,id??null,cancelled]);
            return cancelled;
        },
    });
    const host=vm.createContext({...input.arguments,exchange,PERIOD_D1:86400,_N:N,
        _C:(call,...args)=>call(...args),_D:()=>new Date(at/1000).toISOString(),
        _G(key,...args){ assert.equal(key,'v4'); if (args.length) globals.set(key,args[0]); return globals.get(key); },
        Sleep(ms){ assert.ok(Number.isInteger(ms)&&ms>0); advance(at+ms*1000); },
        Log(){},LogReset(){},LogProfitReset(){},LogProfit(...args){ dateLog.push([at,args]); },
    },{codeGeneration:{strings:false,wasm:false}});
    const options={timeout:60000};
    vm.runInContext(input.source,host,options);
    let termination;
    try {
        vm.runInContext('main();',host,options);
        throw new Error('Authored main unexpectedly returned');
    } catch (error) {
        if (error instanceof Stop) termination='historical_cutoff';
        else if (error.name==='TypeError'&&/^Cannot read properties of null \(reading '(Status|AvgPrice)'\)$/.test(error.message)) {
            termination='authored_null_order_dereference';
            journal.push(['source_error',at,error.message]);
        } else throw error;
    }
    const marked=unrealized(mark[3]);
    return {delay,termination,counts,journal,closed,dateLog,
        terminal:{at,cash,gross,fees,marked_gross:gross+marked,marked_net:gross-fees+marked,mark,position,
            marked_gross_dd:riskSeries.grossDD,marked_net_dd:riskSeries.netDD,open:[...open.values()],
            margin:{markLimits,investedPeak,excessLower,navLower,actualReservePeak}}};
}

try {
    const raw=fs.readFileSync('input1407.json.gz');
    const input=JSON.parse(gunzipSync(raw));
    assert.equal(sha(input.source),input.provenance.source.body_sha256);
    const receipt={input_sha256:sha(raw),worker_sha256:sha(fs.readFileSync(__filename)),starting_cash:CASH,fees:FEES,
        results:[50_000,100_000,200_000].map(delay=>replay(input,delay))};
    fs.writeFileSync(process.argv[2]||'receipt1407.json.gz',gzipSync(JSON.stringify(receipt)));
} catch (error) {
    fs.writeFileSync('error1407.txt',String(error.stack||error));
    process.exitCode=1;
}
