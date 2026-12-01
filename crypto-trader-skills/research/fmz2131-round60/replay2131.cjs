'use strict';

const vm = require('node:vm');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {gunzipSync, gzipSync} = require('node:zlib');
const sha = x => createHash('sha256').update(x).digest('hex');

const COIN = 100_000_000, VALUE = 100 * COIN;
const BALANCE = 25_000, INITIAL_BTC = 90_000_000;
const FEES = [0.001, 0.002];
const N = (x, digits = 4) => Math.trunc(x * 10**digits + Math.sign(x)*1e-8)/10**digits;
class Stop extends Error {}
class InsufficientDepth extends Error {}

function replay(input, delay) {
    const streams = ['quotes','depth','trades'];
    const names = ['Binance','Huobi'];
    const markets = input.venues.map((venue, i) => ({i, cash:BALANCE, coin:INITIAL_BTC, fee:0,
        pending:new Map(), channels:streams.map(name=>venue[name]), idx:[0,0,0], books:[null,null],
        consumption:new Map(), activeBook:null}));
    let at = input.begin, oid = 1, group = null, groups = 0, peak = [0,0], dd = [0,0];
    const operations = [], ledger = [], calls = {}, profitLog = [];
    function count(name) { calls[name] = (calls[name] || 0)+1; }

    function free(m) {
        let lockedQuote = 0, lockedCoin = 0;
        for (const o of m.pending.values()) {
            if (o.side === 1) lockedQuote += o.left*o.limit/VALUE*(1+FEES[m.i]);
            else lockedCoin += o.left;
        }
        const spendable = m.cash-lockedQuote, deliverable = m.coin-lockedCoin;
        assert.ok(spendable > -1e-8 && deliverable >= 0);
        return [spendable, deliverable, lockedQuote, lockedCoin];
    }

    function delta() {
        if (markets.some(m=>!m.books[0])) return [0,0];
        let net = 0, fee = 0;
        for (const m of markets) {
            const q = m.books[0], mid = (q[3]+q[5])/2;
            net += m.cash-BALANCE+(m.coin-INITIAL_BTC)*mid/VALUE;
            fee += m.fee;
        }
        return [net+fee,net];
    }

    function mark() {
        if (at < input.begin) return;
        delta().forEach((value,i)=>{
            peak[i]=Math.max(peak[i],value);
            dd[i]=Math.max(dd[i],peak[i]-value);
        });
    }

    function fill(m,o,price,qty,kind,proof) {
        assert.ok(qty>0 && qty<=o.left && o.side*(price-o.limit)<=0);
        const notional=qty*price/VALUE, fee=notional*FEES[m.i];
        m.fee += fee;
        m.cash -= o.side*notional+fee;
        m.coin += o.side*qty;
        o.left -= qty;
        if (!o.left) m.pending.delete(o.id);
        free(m);
        const event=['fill',at,m.i,o.id,o.side,price,qty,kind,proof,fee,o.group];
        ledger.push(event);
        mark();
    }

    function signed(m,row) {
        let remaining=row[6];
        const eligible=[...m.pending.values()].filter(o=>row[1]>o.submitted &&
            (o.side===1 ? row[4]===0 && row[5]<o.limit : row[4]===1 && row[5]>o.limit));
        eligible.sort((a,b)=>a.side*(b.limit-a.limit)||a.id-b.id);
        for (const order of eligible) {
            const qty=Math.min(remaining,order.left);
            fill(m,order,order.limit,qty,'maker',row);
            remaining -= qty;
            if (!remaining) break;
        }
    }

    function advance(target) {
        const end=Math.min(target,input.end-1);
        while (true) {
            let next=Infinity, selected, channel, view;
            for (const m of markets) for (let k=0;k<streams.length;k++) {
                const row=m.channels[k][m.idx[k]];
                if (row && row[0]<next) { next=row[0]; selected=m; channel=k; view=row; }
            }
            if (next>end) break;
            at=next;
            selected.idx[channel]++;
            if (channel<2) {
                selected.books[channel]=view;
                if (channel===0) mark();
            } else if (selected.pending.size) signed(selected,view);
        }
        at=end;
        assert.ok(markets.every(m=>m.books[0]&&m.books[1]));
        if (target>=input.end) throw new Stop();
    }

    function receive(name) { count(name); advance(at+delay); }

    function order(m,side,p,q) {
        receive(side===1?'Buy':'Sell');
        const limit=Math.round(p*100), qty=Math.floor(q*100000+1e-8)*1000;
        const [available,inventory]=free(m);
        assert.ok(q>0&&p>0&&Number.isFinite(q)&&Number.isFinite(p));
        assert.ok(Math.abs(p-limit/100)<1e-8);
        const reason = (qty*limit/VALUE < 10 ? 'min_notional' :
            side===1 && qty*limit/VALUE*(1+FEES[m.i])>available ? 'insufficient_cash' :
            side===-1 && qty>inventory ? 'insufficient_stock' : null);
        if (reason) {
            ledger.push(['reject',at,m.i,side,limit,qty,reason,group,p,q]);
            return undefined;
        }
        const chosen=m.books[1][0]>=m.books[0][0]?m.books[1]:m.books[0];
        const witness=chosen.slice(0,3);
        if (m.activeBook===null||witness.some((x,i)=>x!==m.activeBook[i])) {
            m.activeBook=witness;
            m.consumption.clear();
        }
        const o={id:oid++,group,side,limit,left:qty,submitted:at};
        m.pending.set(o.id,o);
        ledger.push(['order',at,m.i,o.id,side,limit,qty,witness,group,p,q]);
        let crossed=0;
        for (let idx=side===1?3:5;idx<chosen.length&&o.left;idx+=4) {
            const price=chosen[idx], total=chosen[idx+1];
            if (side*(price-limit)>0) break;
            assert.ok(at-witness[1]<=2_000_000,'Crossing depth stale');
            crossed++;
            const tag=`${side}:${price}`, used=m.consumption.get(tag)||0;
            const filled=Math.min(o.left,total-used);
            if (filled>0) {
                m.consumption.set(tag,used+filled);
                fill(m,o,price,filled,'taker',[...witness,idx,used]);
            }
        }
        if(o.left&&crossed===(chosen.length-3)/4) {
            ledger.push(['depth_stop',at,m.i,o.id,o.left,witness]);
            throw new InsufficientDepth('Crossed only known book levels with a remaining order');
        }
        return o.id;
    }

    advance(input.begin);
    const exchanges=markets.map(m=>Object.freeze({
        GetName(){ return names[m.i]; },
        GetCurrency(){ return 'BTC_USDT'; },
        GetOrders(){
            receive('GetOrders');
            const ids=[...m.pending.keys()];
            ledger.push(['poll',at,m.i,ids]);
            return ids.map(Id=>({Id}));
        },
        GetAccount(){
            receive('GetAccount');
            const [cash,coin,frozen,escrow]=free(m);
            const row={Balance:cash,Stocks:coin/COIN,FrozenBalance:frozen,FrozenStocks:escrow/COIN};
            ledger.push(['account',at,m.i,row]);
            return row;
        },
        GetDepth(){
            receive('GetDepth');
            const main=m.books[1];
            const collect=k=>{
                const rows=[];
                for(let idx=k;idx<main.length;idx+=4) rows.push({Price:main[idx]/100,Amount:main[idx+1]/COIN});
                return rows;
            };
            ledger.push(['depth',at,m.i,main]);
            return {Asks:collect(3),Bids:collect(5)};
        },
        CancelOrder(id){
            receive('CancelOrder');
            const cancelled=m.pending.delete(id);
            ledger.push(['cancel',at,m.i,id,cancelled]);
            return cancelled;
        },
        Buy(p,q){ return order(m,1,p,q); },
        Sell(p,q){ return order(m,-1,p,q); },
    }));
    class LocalDate extends Date { constructor() { super(Math.floor(at/1000)); } }
    const host=vm.createContext({...input.arguments, exchange:exchanges[0], exchanges, Date:LocalDate, _N:N,
        _C:(call,...args)=>call(...args), Log(){}, LogReset(){}, LogProfitReset(){}, GetCommand(){ return null; },
        Sleep(ms){ assert.equal(ms,200); group=null; advance(at+ms*1000); },
        LogStatus(rows){
            group=++groups;
            const status=JSON.parse(rows);
            operations.push([group,at,status.rows.map(x=>[x[5],x[6],x[7],x[8]])]);
        },
        LogProfit(...p){ profitLog.push([at,p]); },
    },{codeGeneration:{strings:false,wasm:false}});

    const options={timeout:60000};
    vm.runInContext(input.source, host, options);
    let termination;
    try {
        vm.runInContext('main();', host, options);
        throw new Error('Unexpected return from source');
    } catch(error) {
        if (error instanceof Stop) termination='historical_cutoff';
        else if (error instanceof InsufficientDepth) termination='insufficient_depth_at_crossing';
        else if (error.name==='TypeError'&&error.message==='e.CancelOrder is not a function') termination='authored_cancel_index_typeerror';
        else throw error;
    }
    return {delay,termination,calls,operations,ledger,profitLog, terminal:{at,delta:delta(),drawdown:dd,
        wallets:markets.map(m=>({cash:m.cash,btc:m.coin,fees:m.fee,orders:[...m.pending.values()], quote:m.books[0]}))}};
}

try {
    const raw=fs.readFileSync('input2131.json.gz');
    const input=JSON.parse(gunzipSync(raw));
    assert.equal(sha(input.source),input.provenance.source.body_sha256);
    const out={input_sha256:sha(raw),worker_sha256:sha(fs.readFileSync(__filename)),fees:FEES,
        wallet:[BALANCE,INITIAL_BTC],results:[50_000,100_000,200_000].map(d=>replay(input,d))};
    fs.writeFileSync(process.argv[2]||'receipt2131.json.gz',gzipSync(JSON.stringify(out)));
} catch(error) {
    fs.writeFileSync('error2131.txt',String(error.stack||error));
    process.exitCode=1;
}
