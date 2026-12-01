'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const vm = require('node:vm');

const script = fs.readFileSync('source4425.js', 'utf8');
const old = JSON.parse(fs.readFileSync('scope4425.json', 'utf8'));
const tape = JSON.parse(fs.readFileSync('execution_inputs4425.json', 'utf8'));
assert.equal(crypto.createHash('sha256').update(script).digest('hex'), old.script_sha256);
const qty = old.quantity;
const taker = 0.0004, maker = 0.0002, maintenance = 0.004;
const openingLeverage = old.defaults.MarginLevel;
const log = [];
const orders = new Map();
const fills = [];
const stored = new Map();
let idSequence = 0;
let phase = 'decision';
let clock = tape.timeline.decision;
let mark = Number(tape.marks.samples.decision.mark_price);
const accounts = [5, 8].map((wallet, i) => ({
    i, wallet, position: 0, avgEntry: 0, cross: false, dual: true,
    direction: '', marginFixed: 0, leverage: 0, contract: '', currency: '',
}));

function liquidation(w) {
    if (w.position > 0) return (w.avgEntry * w.position - w.wallet) / (w.position * (1-maintenance));
    if (w.position < 0) {
        assert.equal(w.cross, false);
        return (w.marginFixed + Math.abs(w.position) * w.avgEntry) / (Math.abs(w.position) * (1+maintenance));
    }
    return 0;
}

function settle(w, order, price, liquidity) {
    const quantity = order.quantity;
    const before = w.position;
    const size = order.side === 'BUY' ? quantity : -quantity;
    assert.equal(w.dual, false);
    const fee = quantity*price*(liquidity === 'maker' ? maker : taker);
    let pnl = 0;
    if (before === 0) {
        assert(!order.reduceOnly);
        w.avgEntry = price;
        w.marginFixed = quantity*price/w.leverage;
        assert(w.wallet >= w.marginFixed+fee);
    } else {
        assert.equal(Math.abs(before), quantity);
        assert.equal(before+size, 0);
        pnl = before*(price-w.avgEntry);
        w.avgEntry = w.marginFixed = 0;
    }
    w.position += size;
    w.wallet += pnl-fee;
    order.avgPrice = price;
    order.status = 'FILLED';
    order.executedQty = quantity;
    fills.push({id:order.orderId, wallet:w.i, effect:before === 0 ? 'open' : 'close',
        side:order.side, amount:quantity, price, liquidity, pnl, fee, receipt_us:clock,
        resulting_position:w.position, resulting_wallet:w.wallet});
}

function fresh(w, fields) {
    const order = {status:'NEW', orderId:++idSequence,symbol:'BTCUSDT',...fields,
        origQty: fields.quantity, executedQty: 0, avgPrice: 0};
    orders.set(order.orderId,[w.i,order]);
    return order;
}

function place(w, px, quantity, side, symbol) {
    assert.equal(w.currency,'BTC_USDT');
    assert.equal(w.contract,'swap');
    assert.equal(w.leverage,openingLeverage);
    assert.equal(symbol,'BTC');
    assert.equal(quantity,qty);
    const key = side === 'BUY' ? ['buy','closesell'] : ['sell','closebuy'];
    assert(key.includes(w.direction));
    const reduceOnly = w.direction === key[1];
    const market = px === -1;
    const order = fresh(w,{type:market ? 'MARKET' : 'LIMIT', price:px, side, reduceOnly, quantity});
    log.push(['order',clock,w.i,w.direction,{...order}]);
    if (market) {
        if (phase === 'decision') {
            assert.equal(w.position,0);
            assert.equal(w.i,side === 'BUY' ? 0 : 1);
            assert(!reduceOnly);
            const witness = tape.market_open[w.i];
            clock = witness.receipt_us;
            settle(w,order,Number(witness.vwap),'taker');
        } else {
            assert.equal(phase,'poll');
            assert.equal(w.i,0);
            assert.equal(side,'SELL');
            assert.equal(w.position,qty);
            assert.equal(accounts[1].position,0);
            clock = tape.timeline.long_receipt;
            settle(w,order,Number(tape.market_close.vwap),'taker');
        }
    } else {
        assert(reduceOnly);
        assert.equal(phase,'decision');
        assert.equal(w.position, w.i === 0 ? qty : -qty);
    }
    return order.orderId;
}

function rawPosition(w) {
    const unreal = w.position*(mark-w.avgEntry);
    return {symbol:'BTCUSDT',positionSide:'BOTH',positionAmt:String(w.position),
        entryPrice:String(w.avgEntry),unRealizedProfit:String(unreal),markPrice:String(mark),
        liquidationPrice:String(liquidation(w)),leverage:String(w.leverage),
        marginType:w.cross ? 'cross' : 'isolated'};
}

const exchanges = accounts.map(w => ({
    GetLabel: () => 'wallet'+w.i,
    GetAccount: () => {
        const unreal = w.position*(mark-w.avgEntry);
        const initialMargin = w.marginFixed;
        const maintMargin = Math.abs(w.position)*mark*maintenance;
        return {Info:{assets:[],positions:[
            {symbol:'BTCUSDT',positionSide:'BOTH',initialMargin,maintMargin,
                unrealizedProfit:unreal,positionInitialMargin:initialMargin,
                leverage:w.leverage,entryPrice:w.avgEntry}],
            totalInitialMargin:initialMargin,totalMaintMargin:maintMargin,
            totalUnrealizedProfit:unreal,totalMarginBalance:w.wallet+unreal,totalWalletBalance:w.wallet}};
    },
    GetPosition: () => [rawPosition(w)],
    GetRawJSON: () => JSON.stringify([rawPosition(w)]),
    IO: (method, verb, api, params, body) => {
        if (method === 'currency') {
            assert.equal(verb,'BTC_USDT');
            w.currency = verb;
            return;
        }
        assert.equal(method,'api');
        if (api === '/fapi/v1/positionSide/dual') {
            if (verb === 'GET') return {dualSidePosition:w.dual};
            assert.equal(verb,'POST');
            assert.equal(params,'dualSidePosition=false');
            w.dual = false;
            log.push(['mode',clock,w.i,'ONE_WAY']);
            return {code:200};
        }
        if (api === '/fapi/v1/marginType') {
            assert.equal(verb,'POST');
            assert.match(params,/^marginType=(CROSSED|ISOLATED)&symbol=BTCUSDT$/);
            w.cross = params.includes('CROSSED');
            log.push(['margin',clock,w.i,w.cross ? 'cross' : 'isolated']);
            return {code:200};
        }
        if (api === '/fapi/v1/order') {
            assert.equal(verb,'POST');
            const order = JSON.parse(body);
            assert.equal(order.symbol,'BTCUSDT');
            assert.equal(order.type,'STOP');
            assert.equal(order.timeInForce,'GTC');
            assert.equal(order.workingType,'MARK_PRICE');
            assert.equal(order.positionSide,'BOTH');
            assert.equal(order.reduceOnly,true);
            assert.equal(Math.abs(w.position),order.quantity);
            const tracked = fresh(w,order);
            log.push(['stop',clock,w.i,{...tracked}]);
            return tracked;
        }
        assert.fail('unmodeled order API '+api);
    },
    GetOrders: () => [...orders.values()].filter(([owner,order]) =>
        owner === w.i && order.status === 'NEW').map(([,order]) => ({Id:order.orderId,Info:order})),
    GetOrder: oid => {
        const [owner,order] = orders.get(oid);
        assert.equal(owner,w.i);
        return {Info:order};
    },
    CancelOrder: oid => {
        const [owner,order] = orders.get(oid);
        assert.equal(owner,w.i);
        const state = order.status;
        if (state === 'NEW') order.status='CANCELED';
        log.push(['cancel',clock,w.i,oid,state,order.status]);
        return state === 'NEW';
    },
    SetDirection: direction => { w.direction = direction; },
    SetContractType: contract => { w.contract = contract; },
    SetMarginLevel: leverage => { w.leverage = leverage; },
    Buy: (px,quantity,symbol) => place(w,px,quantity,'BUY',symbol),
    Sell: (px,quantity,symbol) => place(w,px,quantity,'SELL',symbol),
}));

const offline = {
    ...old.defaults, exchanges,
    HttpQuery: url => {
        if (url === 'https://fapi.binance.com/fapi/v1/exchangeInfo')
            return JSON.stringify({symbols:[{baseAsset:'BTC',symbol:'BTCUSDT',
                filters:[{tickSize:'0.01'},{stepSize:'0.001',minQty:'0.001'}]}]});
        assert.equal(url,'https://fapi.binance.com/fapi/v1/ticker/bookTicker');
        return JSON.stringify([tape.market_bookTicker[phase]]);
    },
    _C: fn => fn(),
    _N: (number,decimals) => Math.trunc(number*10**decimals)/10**decimals,
    _D: () => 'offline',
    _G: (key,...values) => {
        if (values.length) stored.set(key,values[0]);
        return stored.get(key) ?? null;
    },
    Log: (...args) => {
        if (typeof args[0] === 'string' && /error:/i.test(args[0]))
            log.push(['source_error',clock,String(args[0])]);
    },
    Sleep: () => assert.fail('unexpected reattempt or delayed order in bounded run'),
    Date:{now:()=>clock/1000},
};
const context = vm.createContext(offline,{codeGeneration:{strings:false,wasm:false}});
const run = code => vm.runInContext(code,context,{timeout:1000});
run(script);
context.updateStatus = () => undefined;  // UI-only output. All trading source helpers remain native.
run('init(); updateTick(); onTick();');
assert.deepEqual(accounts.map(w=>w.dual),[false,false]);
assert.deepEqual(accounts.map(w=>w.cross),[true,false]);
assert.deepEqual(fills.map(x=>x.effect),['open','open']);
assert.deepEqual(accounts.map(w=>w.position),[qty,-qty]);
assert.equal(log.filter(x=>x[0]==='source_error').length,0);
const protective = [...orders.values()].filter(([,o])=>o.status==='NEW');
assert.equal(protective.length,4);
assert.deepEqual(protective.map(([i,o])=>[i,o.type,o.side,o.price,o.stopPrice||null]),[
    [0,'STOP','SELL',10595.41,10604.41],
    [0,'LIMIT','SELL',10946.70,null],
    [1,'LIMIT','BUY',10594.41,null],
    [1,'STOP','BUY',10945.70,10936.70],
]);
for (const f of tape.funding) {
    clock = Number(f.receipt_us);
    accounts[0].wallet -= Number(f.long_wallet_debit);
    accounts[1].wallet += Number(f.short_wallet_credit);
    log.push(['fund',clock,0,-Number(f.long_wallet_debit)]);
    log.push(['fund',clock,1, Number(f.short_wallet_credit)]);
}
assert.equal(tape.short_target_proof.observed.side,'sell');
const shortTarget = protective[2][1];
assert(Number(tape.short_target_proof.observed.price) < shortTarget.price);
assert(Number(tape.short_target_proof.observed.amount) >= shortTarget.quantity);
clock = tape.timeline.short_receipt;
mark = Number(tape.marks.samples.short_receipt.mark_price);
settle(accounts[1],shortTarget,shortTarget.price,'maker');
assert.deepEqual(accounts.map(w=>w.position),[qty,0]);
clock = tape.timeline.poll;
mark = Number(tape.marks.samples.poll.mark_price);
phase = 'poll';
assert(mark > liquidation(accounts[0])+10);
assert(mark > protective[0][1].stopPrice);
let halt;
try { run('updateAccount(exchanges[0]); updateAccount(exchanges[1]); updateTick(); onTick();'); }
catch (e) { halt = String(e); }
assert.match(halt,/^1317 /);
assert.equal(fills.length,4);
assert(fills.every(x=>x.amount===qty));
assert.deepEqual(accounts.map(w=>w.position),[0,0]);
assert.equal([...orders.values()].filter(([,order])=>order.status==='NEW').length,0);
assert.equal(protective[0][1].status,'CANCELED');
assert.equal(protective[1][1].status,'CANCELED');
assert.equal(protective[2][1].status,'FILLED');
assert.equal(protective[3][1].status,'CANCELED');
assert.equal(log.filter(x=>x[0]==='source_error').length,0);
assert(log.some(x=> x[0]==='cancel' && x[4]==='FILLED' && x[5]==='FILLED'));
fs.writeFileSync(process.argv[2],JSON.stringify({fills,halt,orders:[...orders.values()],log,accounts},null,2)+'\n');
