'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { createHash } = require('node:crypto');
const { gunzipSync } = require('node:zlib');

const digest = raw => createHash('sha256').update(raw).digest('hex');
const FACE = 100, INITIAL = 0.5, FEE = 0.0005, LEVERAGE = 10, MAX_BOOK_AGE = 2_000_000;
const NAMES = ['Futures_OKCoin', 'Futures_HuobiDM'];
const directionInfo = {
  buy: [1, 1, false], sell: [-1, -1, false],
  closebuy: [-1, 1, true], closesell: [1, -1, true],
};

class End extends Error {}
class NeedEvidence extends Error {}

function replay(data, latencyMs) {
  const latency = latencyMs * 1000;
  const market = data.venues.map(raw => ({
    depth: raw.depth, prints: raw.prints, atDepth: 0, atPrint: 0, book: null, print: null,
    direction: null, currency: 'BTC_USD', contract: null, leverage: null,
    cash: INITIAL, positions: {1: [], '-1': []}, currentWitness: null, used: new Map(),
    minAvailable: INITIAL, totalFee: 0,
  }));
  const counts = {};
  const orderLog = [], decisions = [], closed = [];
  const snapshot = new Map();
  const logEvents = [];
  let pendingPair = [];
  let at = data.start, poll = 0, peak = 0, dd = 0, context;
  let complete = false, stopped = null;

  function count(key) {
    counts[key] = (counts[key] || 0) + 1;
  }

  function unrealized(m, pos, midpoint) {
    return Object.entries(pos).reduce((total, [side, lots]) => (
      total + Number(side) * lots.reduce((carry, lot) => (
        carry + lot.amount * FACE * (1 / lot.price - 1 / midpoint)
      ), 0)
    ), 0);
  }

  function marked(takePeak) {
    if (market.some(m => !m.book)) return 0;
    let total = 0;
    for (const m of market) {
      const midpoint = (m.book[3] + m.book[5]) / 2000;
      const amount = [...m.positions[1], ...m.positions[-1]].reduce((s, lot) => s + lot.amount, 0);
      const settled = m.cash + unrealized(m, m.positions, midpoint);
      const available = settled - amount * FACE / (midpoint * LEVERAGE);
      m.minAvailable = Math.min(m.minAvailable, available);
      if (takePeak) assert.ok(available > 0 && settled > amount * FACE / midpoint * .05);
      total += settled - INITIAL;
    }
    if (takePeak) {
      peak = Math.max(peak,total);
      dd = Math.max(dd,peak-total);
    }
    return total;
  }

  function advance(target) {
    const limit = Math.min(target, data.end - 1);
    assert.ok(limit >= at || at === data.start);
    while (true) {
      let next = null;
      for (const m of market) {
        const a = m.depth[m.atDepth], b = m.prints[m.atPrint];
        for (const [row, ch] of [[a,'depth'],[b,'print']]) {
          if (row && (!next || row[0] < next.row[0])) next = { m, row, ch };
        }
      }
      if (!next || next.row[0] > limit) break;
      at = next.row[0];
      if (next.ch === 'depth') {
        next.m.book = next.row;
        next.m.atDepth++;
        if (at >= data.start) marked(true);
      } else {
        next.m.print = next.row;
        next.m.atPrint++;
      }
    }
    at = limit;
    if (target >= data.end) throw new End();
  }

  function position(m) {
    return [1,-1].flatMap(side => {
      const orders = m.positions[side];
      const amount = orders.reduce((s,x)=>s+x.amount,0);
      if (!amount) return [];
      return [{Type: side === 1 ? 0 : 1, Amount: amount,
        Price: amount / orders.reduce((s,o)=>s+o.amount/o.price,0)}];
    });
  }

  function levels(book, side) {
    const start = side === 1 ? 3 : 5;
    const rows = [];
    for (let i = start; i < book.length; i += 4) {
      const p = book[i], q = book[i+1];
      if (!p || !q) break;
      rows.push([p,q]);
    }
    return rows;
  }

  function execute(venue, action, price, amount, dir, issued) {
    const m = market[venue];
    const [side, posSide, closing] = directionInfo[dir];
    assert.equal(action, side === 1 ? 'Buy' : 'Sell');
    assert.equal(price, -1);
    assert.ok(Number.isInteger(amount) && amount > 0);
    const book = m.book;
    assert.ok(book[0] <= at);
    const available = levels(book, side).slice(0, venue === 1 ? 1 : 5);
    const witness = [book[0],book[1],book[2]];
    const key = witness.join(':');
    if (key !== m.currentWitness) {m.used.clear();m.currentWitness=key;}
    const remainingVisible = available.reduce((carry, [p,q]) => carry+q-(m.used.get(side+':'+p)||0),0);
    if (at - book[2] > MAX_BOOK_AGE || remainingVisible < amount) {
      throw new NeedEvidence(JSON.stringify({
        venue, at, issued, side, closing, amount, available:remainingVisible, book_id:witness,
        reason: at-book[2]>MAX_BOOK_AGE ? 'Stale execution book' : 'Insufficient published executable volume',
      }));
    }

    const lots = m.positions[posSide];
    const min = lots.reduce((s,x)=>s+x.amount,0);
    if (closing) assert.ok(amount <= min);
    const receipt={id:orderLog.length+1, venue, poll, at, issued, side, posSide, closing,
      amount, witness, fills:[], matched:[], gross:0, entryFee:0, exitFee:0};
    let remaining = amount;
    for (const [p,q] of available) {
      const idx = side+':'+p;
      const used = m.used.get(idx) || 0;
      const n = Math.min(remaining,q-used);
      if (!n) continue;
      const px = p / 1000;
      const fee = n * FACE / px * FEE;
      m.cash -= fee;
      m.totalFee += fee;
      if (closing) {
        receipt.exitFee+=fee;
        let slice = n;
        while (slice) {
          const lot = lots[0];
          const take = Math.min(lot.amount,slice);
          const g = posSide * take * FACE * (1 / lot.price - 1 / px);
          const f = take * FACE / lot.price * FEE;
          receipt.gross+=g;
          receipt.entryFee+=f;
          m.cash+=g;
          receipt.matched.push({openId:lot.id,quantity:take,entry:lot.price,exit:px,gross:g,entryFee:f});
          lot.amount-=take;
          if (!lot.amount) lots.shift();
          slice-=take;
        }
      } else {
        lots.push({id:receipt.id,amount:n,price:px});
      }
      receipt.fills.push([p,n,q,used,fee]);
      m.used.set(idx,used+n);
      remaining-=n;
      if (!remaining) break;
    }
    assert.equal(remaining,0);
    orderLog.push(receipt);
    pendingPair.push(receipt);
    if (pendingPair.length===2) {
      const [a,b]=pendingPair;
      assert.deepEqual([a.venue,b.venue,a.side,a.closing,a.amount,a.poll],[0,1,-b.side,b.closing,b.amount,b.poll]);
      if (a.closing) {
        const gross=a.gross+b.gross, fee=a.entryFee+b.entryFee+a.exitFee+b.exitFee;
        closed.push({at, poll, quantity:a.amount, orders:[a.id,b.id], gross, fee, net:gross-fee});
      }
      pendingPair=[];
    }
    marked(true);
    return receipt.id;
  }

  function request(m, venue, name, args) {
    count(name);
    const sent=at, when=at+latency, dir=m.direction;
    return {wait() {
      if (when>at) advance(when);
      if (name==='GetAccount') return {Stocks:m.cash};
      if (name==='GetTicker') return m.print ? {Last:m.print[3]/1000} : null;
      if (name==='GetDepth') {
        if (!m.book || at-m.book[0] > 4_000_000) return null;
        const book=m.book;
        return {Asks:levels(book,1).map(([p,q])=>({Price:p/1000,Amount:q})),
                Bids:levels(book,-1).map(([p,q])=>({Price:p/1000,Amount:q})),
                Witness: book.slice(0,3)};
      }
      if (name==='Buy' || name==='Sell') return execute(venue,name,...args,dir,sent);
      throw new Error('Unexpected Go '+name);
    }};
  }

  advance(data.start);
  const exchange = market.map((m, id) => ({
    GetName:()=>NAMES[id], GetCurrency:()=>m.currency,
    GetAccount:()=>request(m,id,'GetAccount',[]).wait(),
    SetContractType(type) {assert.equal(type,'quarter');m.contract=type;},
    SetRate(rate) {assert.equal(rate,1);},
    SetPrecision(p,n) {assert.deepEqual([p,n],[3,1]);},
    SetMarginLevel(level) {assert.equal(level,10);m.leverage=level;},
    IO(key,symbol) {assert.deepEqual([key,symbol],['currency','BTC_USD']);m.currency=symbol;return true;},
    SetDirection(dir) {assert.ok(dir in directionInfo);m.direction=dir;},
    Go:(method,...args)=>request(m,id,method,args),
    GetPosition() {count('GetPosition');advance(at+latency); return position(m);},
    GetOrders() {count('GetOrders');advance(at+latency);return [];},
    GetRecords(period) {
      assert.equal(id,0);
      assert.equal(period,60);
      count('GetRecords');
      advance(at+latency);
      poll++;
      return [{Time:Math.floor(m.print[2]/60_000_000)*60_000}];
    },
  }));
  const Clock = class extends Date {
    constructor(...args) {super(...(args.length ? args : [Math.floor(at/1000)]));}
  };
  context=vm.createContext({
    ...data.defaults, exchanges:exchange, Date:Clock, PD_LONG:0, PD_SHORT:1,PERIOD_M1:60,
    IsVirtual:()=>false, GetCommand:()=>null, _C:(fn,...args)=>fn(...args),
    Chart:()=>({update(){},add(){}}), LogStatus:()=>{}, Log:(s)=> {
      if (typeof s==='string' && s.startsWith('价差发生反转')) count('reverse_spread_closes');
    },
    _G:(key,...args)=>args.length ? snapshot.set(key,args[0]):snapshot.get(key)??null,
    Sleep:ms=>advance(at+ms*1000), __trace:(d, e, i)=>{
      decisions.push({at,poll,dir:d.TYPE,spread:d.DIFFERENT,index:i.SpreadIndex,used:i.UsedAmount,
        last:i.LastArbitrageType,witness:e.map(d=>d.depth.Witness),quantities:e.map(v=>[v.LongPosition[1],v.ShortPosition[1]])});
    },
  }, {codeGeneration:{strings:false,wasm:false}});
  try {
    vm.runInContext(data.source,context,{timeout:120000});
    vm.runInContext(`
      var originalPriceDifferent = GetPriceDifferent;
      GetPriceDifferent = function(input) {
        var output = originalPriceDifferent(input);
        __trace(output,input,curArbitrageInfo[curVarietiesIndex[1]]);
        return output;
      };
      main();
    `,context,{timeout:120000});
    throw new Error('Unexpected return from original strategy');
  } catch (e) {
    if (e instanceof End) complete=true;
    else if (e instanceof NeedEvidence) stopped=JSON.parse(e.message);
    else throw e;
  }
  return {
    latencyMs, complete, stopped, endpoint:at, counts, decisions, orderLog, closed,
    markedNet:marked(false), markedDrawdown:dd, pendingPair:pendingPair.map(x=>x.id),
    open:market.map((m)=>position(m)), balances:market.map(m=>m.cash),
    minAvailable:market.map(m=>m.minAvailable), allFees:market.map(m=>m.totalFee),
  };
}

const [inputFile,outputFile] = process.argv.slice(2);
const raw=fs.readFileSync(inputFile);
const data=JSON.parse(gunzipSync(raw));
assert.equal(digest(Buffer.from(data.source)),data.source_evidence.source_sha256);
const tests=[50,25,100].map(ms=>replay(data,ms));
for (const r of tests) process.stdout.write(JSON.stringify({
  latency:r.latencyMs, complete:r.complete, stopped:r.stopped, orders:r.orderLog.length,
  closed:r.closed.length, net:r.closed.reduce((s,x)=>s+x.net,0), endpoint:r.endpoint,open:r.open,
})+'\n');
const output={input_sha256:digest(raw), feePerLeg:FEE,face:FACE, leverage:LEVERAGE, initialWalletEach:INITIAL,
  source_evidence:data.source_evidence,results:tests, authoredDefaults:data.defaults};
fs.writeFileSync(outputFile,JSON.stringify(output)+'\n');
