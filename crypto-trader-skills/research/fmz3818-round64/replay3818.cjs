'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const zlib = require('node:zlib');
const path = require('node:path');
const crypto = require('node:crypto');

const month = process.argv[2] || '08';
const startSeconds = Number(process.argv[3] || 58200);
const stopSeconds = Number(process.argv[4] || 85800);
const output = process.argv[5] || 'replay3818.gz';
const latencies = (process.argv[6] || '50,100,200').split(',').map(Number);
const coins = ['BTC', 'ETH', 'TRX', 'LTC'];
const values = {BTC: .01, ETH: .1, TRX: 1000, LTC: 1};
const ticks = {BTC: .1, ETH: .01, TRX: .00001, LTC: .01};
const start = Date.parse('2021-' + month + '-01T00:00:00Z') + startSeconds * 1000;
const stop = start + (stopSeconds - startSeconds) * 1000;
const symbols = coins.flatMap(coin => [coin + '-USDT-SWAP', coin + '-USDT-210924']);
const info = symbols.map(s => {
  const coin = s.split('-')[0];
  return {instId: s, lotSz: '1', tickSz: String(ticks[coin]), ctVal: String(values[coin]), minSz: '1'};
});
const startEquity = 10000;
const feeRate = .0005;
const lever = 5;
const maintenanceMaxRate = .05;
const quoteMaxAge = 60 * 1000 * 1000;
const checksum = s => crypto.createHash('sha256').update(s).digest('hex');
function script(filename) {
  const body = fs.readFileSync(path.join(__dirname, filename), 'utf8');
  const match = body.match(/^\x60{3}\s*javascript\r?\n([\s\S]*?)^\x60{3}\s*$/m);
  assert.ok(match, filename);
  return {text: match[1], archive_sha256: checksum(body), body_sha256: checksum(match[1])};
}
const author = script('3818.md');
const helper = script('template-276298.md');
const bands = new Map(symbols.map(s => {
  const f = path.join(__dirname, month === '08' ? '' : '2021-' + month + '-01', 'input3818', s + '.bin');
  const buf = fs.readFileSync(f);
  assert.ok(buf.length > 0 && buf.length % 48 === 0, s);
  return [s, buf];
}));
const rawFunding = month === '07' ? JSON.parse(fs.readFileSync(path.join(__dirname,'2021-07-01','funding3818.json'),'utf8')) : {};
const fundingClocks = Object.keys(rawFunding).map(Number).filter(t=>start<t && t<=stop).sort((a,b)=>a-b);
class ReplayEnd extends Error {}
const nearTerm = s => s.endsWith('-SWAP');
function typedRows(items, type) {
  assert.ok(type === 'SWAP' || type === 'FUTURES');
  return items.filter(x => nearTerm(x.instId) === (type === 'SWAP'));
}
const round = n => Number(n.toFixed(12));
function replay(delay) {
  let now = start;
  let marginWorst = Infinity;
  let mmHeadroomWorst = Infinity;
  let maxUsage = 0;
  let grossRealized = 0, feeDebited = 0, fundingCash = 0, fundingCursor = 0, markPeak = startEquity, markedDD = 0;
  let positions = new Map(symbols.map(s => [s, {qty: 0, price: 0}]));
  let lastStart = null;
  let simulated = false;
  const requests = [], fills = [], decisions = [], marks = [], cycles = [], pending = [], pairReceipts = [], funding = [];
  const quotePointers = new Map(symbols.map(s => [s, 0]));
  const consumed = new Map();
  const packet = new Map();
  const counters = {polls: 0, statusCalls: 0, initialPositions: 0, balance: 0, instrumentReads: 0, reportErrors: []};
  let groupId = 0, previousDirection = null, callbackCount = 0;
  const g = new Map();

  function quote(s) {
    const timeline = bands.get(s);
    let offset = quotePointers.get(s);
    assert(timeline && offset >= 0);
    while (offset+48 < timeline.length && timeline.readDoubleLE(offset+48) <= now*1000) offset += 48;
    quotePointers.set(s, offset);
    const [visible, ex, ask, bid, askQty, bidQty] = Array.from({length: 6}, (_, i) => timeline.readDoubleLE(offset + i*8));
    assert(ex <= visible && visible <= now*1000 && now*1000-visible <= quoteMaxAge, [s, now, visible, ex].join(' '));
    assert(ask >= bid && bid > 0 && askQty > 0 && bidQty > 0, [s, now, ask, bid].join(' '));
    return {instId:s, visible, ex, ask, bid, askQty, bidQty};
  }
  function equity() {
    let floating = 0, notional = 0;
    for (const [s,p] of positions) {
      if (!p.qty) continue;
      const q = quote(s), value = values[s.split('-')[0]];
      floating += p.qty * value * ((q.ask+q.bid)/2-p.price);
      notional += Math.abs(p.qty) * value * (q.ask+q.bid)/2;
    }
    return {mark: startEquity + grossRealized - feeDebited + fundingCash + floating, notional, floating};
  }
  function mark() {
    const m = equity();
    const initMargin = m.notional / lever;
    markPeak = Math.max(markPeak, m.mark);
    markedDD = Math.max(markedDD, (markPeak-m.mark) / markPeak);
    maxUsage = Math.max(maxUsage, initMargin);
    marginWorst = Math.min(marginWorst, m.mark-initMargin);
    mmHeadroomWorst = Math.min(mmHeadroomWorst, m.mark-2*maintenanceMaxRate*m.notional);
    marks.push([now, round(m.mark), round(m.notional)]);
    assert(marginWorst > 0 && mmHeadroomWorst > 0);
    return m;
  }
  function getAccount() {
    counters.balance++;
    const state = equity();
    return {code:'0',data:[{details:[{ccy:'USDT', availEq: String(state.mark-state.notional/lever), ordFrozen:'0', eq:String(state.mark)}]}]};
  }
  function getPosition(s) {
    const p = positions.get(s);
    assert(p);
    counters.initialPositions++;
    return {code:'0',data:p.qty ? [{instId:s,pos:String(Math.abs(p.qty)),avgPx:String(p.price),posSide:p.qty>0?'long':'short',lever:String(lever)}]:[]};
  }
  function advance(target) {
    assert(target >= now && target <= stop);
    while (Math.min(pending[0]?.at ?? Infinity, fundingClocks[fundingCursor] ?? Infinity) <= target) {
      const due = fundingClocks[fundingCursor] ?? Infinity;
      if (due <= (pending[0]?.at ?? Infinity)) {
        now = due;
        fundingCursor++;
        for (const row of rawFunding[String(due)]) {
          const qty = positions.get(row.symbol).qty;
          const cash = -qty * values[row.symbol.split('-')[0]] * Number(row.funding_rate) * Number(row.mark_price);
          fundingCash += cash;
          funding.push({...row, at_ms:due, quantity:qty, cash:round(cash)});
        }
        mark();
        continue;
      }
      const job = pending.shift();
      now = job.at;
      job.result = job.f();
      job.done = true;
    }
    now = target;
  }
  function schedule(f) {
    const job = {at: now+delay, f, done:false};
    if (job.at > stop) throw new ReplayEnd('Scope ended before scheduled callback');
    pending.push(job);
    return {wait() {
      if (!job.done) advance(job.at);
      assert(job.done);
      return job.result;
    }};
  }
  function trade(qs) {
    const result = Object.fromEntries(new URLSearchParams(qs));
    const s = result.instId;
    assert(simulated && positions.has(s) && result.tdMode === 'cross' && result.ordType === 'market' && result.sz === '1');
    assert(['buy','sell'].includes(result.side) && ['long','short'].includes(result.posSide));
    const qstart = now;
    const req = { ...result, submitted_ms: qstart, group: groupId+1 };
    if (requests.length % 2 === 0) {
      assert(nearTerm(s) && !packet.has(groupId+1));
      packet.set(groupId+1, []);
    } else {
      assert(!nearTerm(s) && requests.at(-1).submitted_ms === now);
      groupId++;
    }
    requests.push(req);
    return schedule(() => {
      const q = quote(s);
      const side = result.side === 'buy' ? 1 : -1;
      const posSide = result.posSide === 'long' ? 1 : -1;
      const opening = side === posSide;
      assert.equal(posSide, nearTerm(s)? 1 : -1);
      const qkey = [s, side, q.visible, q.ex].join(':');
      const cap = side > 0 ? q.askQty : q.bidQty;
      const price = side > 0 ? q.ask : q.bid;
      const p = positions.get(s);
      const ct = values[s.split('-')[0]];
      const fee = ct*price*feeRate;
      const realized = opening ? 0 : posSide*ct*(price-p.price);
      assert(1 + (consumed.get(qkey)||0) <= cap, 'Displayed one-contract size unavailable');
      assert(opening || p.qty * posSide >= 1, 'Original close had no hedge-mode position');
      const state = equity();
      assert(!opening || state.mark-(state.notional+ct*price)/lever-fee > 0);
      consumed.set(qkey, 1 + (consumed.get(qkey)||0));
      if (opening) p.price = (p.price*Math.abs(p.qty)+price)/(Math.abs(p.qty)+1);
      p.qty += side;
      if (!p.qty) p.price = 0;
      feeDebited += fee;
      grossRealized += realized;
      const fill = { ...req, at_ms:now, price, cap, quote_us:q.visible, exchange_us:q.ex, opening, fee:round(fee), realized:round(realized), quantity_after:p.qty };
      fills.push(fill);
      const batch = packet.get(req.group);
      batch.push(fill);
      if (batch.length === 2) {
        assert(batch[0].opening === batch[1].opening && batch[0].instId.split('-')[0] === batch[1].instId.split('-')[0]);
        pairReceipts.push(batch);
      }
      mark();
      return {code:'0', data:[{ordId:'offline-'+fills.length,sCode:'0',sMsg:''}]};
    });
  }
  const clockDate = class extends Date {
    constructor(...args) { super(...(args.length ? args : [now])); }
    static now() { return now; }
  };
  const ctx = vm.createContext({
    Date: clockDate, $:{},
    strNearContractType: coins.map(c=>c+'-USDT-SWAP').join(','),
    strFarContractType: coins.map(c=>c+'-USDT-210924').join(','),
    interval: 8000, diff:0.005, hedgeAmount:1, isReset:false, isSimulate:true,
    LOG_TYPE_BUY:0, LOG_TYPE_SELL:1,
    _: {each(obj, f) {
      if (Array.isArray(obj)) obj.forEach(f);
      else if (obj) Object.entries(obj).forEach(([k,v])=>f(v,k));
    }},
    _N:(x,places)=>Number(Number(x).toFixed(places)),
    _D:()=>new Date(now).toISOString(),
    _G:(...args)=>{
      if (args.length===1) return g.get(args[0]);
      assert.equal(args.length,2);
      g.set(args[0],args[1]);
    },
    Chart:()=>({reset(){}, add(){}}),
    Log:(...args)=>{
      if (String(args[0]).startsWith('错误：')) counters.reportErrors.push(args.map(String));
    },
    LogProfit:()=>{},
    LogStatus(){
      counters.statusCalls++;
      mark();
    },
    Sleep(ms){
      assert.equal(ms,8000);
      if (now + ms + 3*delay > stop) throw new ReplayEnd('Natural replay window finished after last complete strategy cycle');
      advance(now+ms);
    },
    HttpQuery(url) {
      const match = /^https:\/\/www\.okex\.com\/api\/v5\/public\/instruments\?instType=(SWAP|FUTURES)$/.exec(url);
      assert(match, url);
      counters.instrumentReads++;
      return JSON.stringify({data:typedRows(info,match[1])});
    },
    HttpQuery_Go(url) {
      const match = /^https:\/\/www\.okex\.com\/api\/v5\/market\/tickers\?instType=(SWAP|FUTURES)$/.exec(url);
      assert(match, url);
      if (match[1] === 'SWAP') {
        lastStart=now;
        counters.polls++;
      }
      const expected = typedRows(info,match[1]);
      return schedule(() => {
        const rows = expected.map(({instId})=>quote(instId));
        decisions.push([lastStart,now,match[1],rows]);
        return JSON.stringify({data:rows.map(r=>({
          instId:r.instId,bidPx:String(r.bid),bidSz:String(r.bidQty),askPx:String(r.ask),askSz:String(r.askQty)
        }))});
      });
    },
    exchange:{
      GetName:()=> 'Futures_OKCoin',
      GetLabel:()=> 'Offline historical OKX public quotes',
      IO(kind,method,route,query) {
        if (kind === 'simulate') {
          assert(method === true && !route && !query);
          simulated=true;
          return true;
        }
        assert(kind==='api' && method==='GET');
        if (route === '/api/v5/account/balance') {
          assert.equal(query,'ccy=USDT');
          return getAccount();
        }
        assert.equal(route,'/api/v5/account/positions');
        return getPosition(new URLSearchParams(query).get('instId'));
      },
      Go(kind,scope,method,route,query) {
        assert(kind==='IO' && scope==='api');
        if (method === 'GET' && route === '/api/v5/account/balance') {
          assert.equal(query,undefined);
          return schedule(getAccount);
        }
        assert(method==='POST' && route==='/api/v5/trade/order');
        return trade(query);
      },
      SetDirection(d){ previousDirection=d; },
      Log(_type,_price,qty,s,ret) {
        assert(['sell','buy','closesell','closebuy'].includes(previousDirection) && qty===1 && positions.has(s));
        assert(ret.data[0].sCode==='0');
        callbackCount++;
      },
    },
  }, {codeGeneration:{strings:false,wasm:false}});
  vm.runInContext(helper.text,ctx,{filename:'FMZ-276298-original.js',timeout:3000});
  vm.runInContext(author.text,ctx,{filename:'FMZ-288559-original.js',timeout:3000});
  let ended = false;
  try { vm.runInContext('main()',ctx,{timeout:90000}); }
  catch (error) { if (error instanceof ReplayEnd) ended = true; else throw error; }
  assert(ended && simulated && counters.polls===counters.statusCalls && counters.instrumentReads===4 && pending.length===0);
  assert(counters.reportErrors.length===0, JSON.stringify(counters.reportErrors));
  vm.runInContext('onexit()',ctx,{timeout:3000});
  assert.equal(g.get('initTotalEquity'),startEquity);
  assert.equal(g.get('nets').length,4);
  assert.equal(callbackCount,fills.length);
  advance(stop);
  const end = mark();
  for (const coin of coins) {
    const nearby = positions.get(coin+'-USDT-SWAP');
    const farther = positions.get(coin+'-USDT-210924');
    assert.equal(nearby.qty+farther.qty,0);
  }
  const openFees = new Map(coins.map(c=>[c,{quantity:0,fee:0,funding:0}]));
  let fundingIndex = 0;
  let closedFunding = 0;
  let closedGross=0, closedNet=0, closedHigh=startEquity, closedDD=0, wins=0;
  for (const [near, far] of pairReceipts) {
    while (fundingIndex < funding.length && funding[fundingIndex].at_ms <= near.at_ms) {
      const f = funding[fundingIndex++];
      const row = openFees.get(f.symbol.split('-')[0]);
      assert.equal(row.quantity, f.quantity);
      row.funding += f.cash;
    }
    const coin = near.instId.split('-')[0];
    const o = openFees.get(coin);
    if (near.opening) {
      o.quantity++;
      o.fee += near.fee+far.fee;
      continue;
    }
    assert(o.quantity > 0);
    const openingFee = o.fee/o.quantity;
    const fundingForClose = o.funding/o.quantity;
    o.quantity--;
    o.fee -= openingFee;
    o.funding -= fundingForClose;
    closedFunding += fundingForClose;
    const gross = near.realized+far.realized;
    const net = gross-near.fee-far.fee-openingFee+fundingForClose;
    closedGross += gross;
    closedNet += net;
    closedHigh = Math.max(closedHigh,startEquity+closedNet);
    closedDD = Math.max(closedDD, (closedHigh-startEquity-closedNet)/closedHigh);
    if (net > 0) wins++;
    cycles.push({coin,at_ms:near.at_ms,gross:round(gross),net:round(net),fees:round(near.fee+far.fee+openingFee),funding:round(fundingForClose),close_group:near.group});
  }
  return {delay,counters,requests,fills,decisions,marks,cycles,funding,finalPositions:Object.fromEntries(positions),
    grid:Object.fromEntries(g.get('nets').map(n=>[n.symbol,n.net])),
    metrics:{trades:cycles.length,wins,win_rate:cycles.length?wins/cycles.length:null,
      gross_pnl:round(closedGross),net_pnl:round(closedNet), max_drawdown:round(closedDD),
      total_fees:round(feeDebited),total_funding:round(fundingCash),closed_funding:round(closedFunding),marked_net:round(end.mark-startEquity),marked_dd_ratio:round(markedDD),
      margin_min_headroom:round(marginWorst),margin_max_used:round(maxUsage),mark_stress_min_headroom:round(mmHeadroomWorst),
      open_pairs:[...openFees.values()].reduce((a,x)=>a+x.quantity,0)}};
}
const report = {source_sha256:author.archive_sha256,source_body_sha256:author.body_sha256,
  official_helper_sha256:helper.archive_sha256,helper_body_sha256:helper.body_sha256,start_ms:start,stop_ms:stop,
  initial_wallet:startEquity,leverage:lever,fee_rate:feeRate,maintenance_bound:maintenanceMaxRate,
  quote_max_age_us:quoteMaxAge,instruments:info,results:latencies.map(replay)};
fs.writeFileSync(path.join(__dirname,output),zlib.gzipSync(JSON.stringify(report),{level:6}));
for (const row of report.results) process.stdout.write(JSON.stringify({latency:row.delay,...row.metrics})+'\n');
