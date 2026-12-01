'use strict';

// Runs the exact archived JavaScript using read-only quote recordings and in-memory hosts.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = __dirname;
const oldRoot = path.resolve(root, '../../round68/delta245');
const sourceFile = path.join(oldRoot, '245.md');
const raw = fs.readFileSync(sourceFile);
const previous = JSON.parse(fs.readFileSync(path.join(oldRoot, 'fmz-round57-245-deribit-hedge.json')));
const expression = new RegExp('^' + String.fromCharCode(96).repeat(3) + ' javascript\\r?\\n([\\s\\S]+?)^' + String.fromCharCode(96).repeat(3) + '$','m');
const rawCode = raw.toString('utf8').match(expression);
assert.ok(rawCode);
const source = rawCode[1].replace(/\r\n/g, '\n');
const sha = (input) => createHash('sha256').update(input).digest('hex');
assert.equal(sha(raw), previous.proof.raw_sha256);
assert.equal(sha(source), previous.proof.javascript_sha256);

const dates = ['2021-04-01','2021-05-01','2021-06-01'];
const option = 'BTC-25JUN21-12000-C';
const future = 'BTC-PERPETUAL';
const quantity = 0.1;
const initialBTC = 0.1;
const optionCommission = 0.0003;
const primaryFutureFee = 0.0005;
const sensitivityFutureFee = 0.00075;
const thresholdBound = 0.002;
const BASE = 'https://www.deribit.com';
const nativeExit = process.argv.includes('--native-exit');
const epsilon = 1e-12;

// A separate Node context has neither network functions, modules, credentials nor external order methods.
const sourceScript = new vm.Script(source + '\nmain();', {filename:'unchanged-fmz-245.js'});
const n = (x) => x === '' ? null : Number(x);

function priceState(sample) {
  const [time, obbo, greek, fbbo, fticker, funding, optionDepth] = sample;
  const book = ([receive, venue, ask, asksize, bid, bidsize]) =>
    ({receive, venue, ask:n(ask), asksize:n(asksize), bid:n(bid), bidsize:n(bidsize)});
  assert.ok([obbo, greek, fbbo, fticker].every((x) => x[0] <= time));
  return {
    time, optionBook:book(obbo), futureBook:book(fbbo), optionDepth,
    optionMark:n(greek[2]), delta:n(greek[3]), futureMark:n(fticker[2]),
    index:n(fticker[3]), optionUnderlying:n(greek[4]),
    funding:funding[1], fundingRate:n(fticker[4]),
    greekTime:greek[0], perpTickerTime:fticker[0],
  };
}

function replay(fixture, config) {
  const {threshold, latency, futureFee} = config;
  const samples = fixture.samples.map(priceState);
  const fillFrames = fixture.fills_by_latency[String(latency)].map(priceState);
  const optionClosePoll = samples.length - (nativeExit ? 3 : 1);
  const stop = new Error('Completed fixed historical interval');
  const fills = [];
  const refusals = [];
  const thresholdsSeen = [];
  let poll = 0;
  let optionSize = 0;
  let perpUSD = 0;
  let optionCash = 0;
  let perpReciprocal = 0;
  let fees = 0;
  let funding = 0;
  let previousFunding = null;
  let preManualNetDelta = null;
  let perpFees = 0;
  let optionFees = 0;
  let peak = initialBTC;
  let drawdownBTC = 0;
  let drawdownOfEquity = 0;
  let minimumMarginHeadroom = Infinity;
  let largestAbsoluteDeltaDuringHolding = 0;
  let peakDeltaAfterFirstHedge = 0;
  let seenHedge = false;
  let entry = null;
  let exit = null;
  let runUnableToOpen = false;
  const queued = [];
  const quantizedTicks = [];
  const pollStats = [];

  function ntd(frame) {
    // Deribit position-size-in-coin sample equals USD nominal / contract mark.
    return optionSize*(frame.delta-frame.optionMark) + perpUSD/frame.futureMark;
  }

  function advanceFunding(frame) {
    if (previousFunding !== null) {
      funding -= perpUSD * (frame.funding-previousFunding);
    }
    previousFunding = frame.funding;
  }

  function updateValuation(frame) {
    const perpUnrealized = perpReciprocal-perpUSD/frame.futureMark;
    const remainingCashEquity = initialBTC+optionCash+perpUnrealized+funding-fees;
    const equity = remainingCashEquity+optionSize*frame.optionMark;
    const required = Math.abs(perpUSD)/frame.futureMark*0.02;
    minimumMarginHeadroom = Math.min(minimumMarginHeadroom,remainingCashEquity-required);
    assert.ok(remainingCashEquity > required - epsilon);
    peak = Math.max(peak,equity);
    drawdownBTC = Math.max(drawdownBTC,peak-equity);
    drawdownOfEquity = Math.max(drawdownOfEquity,(peak-equity)/peak);
    return equity;
  }

  function fill(intent, frame, explicitExternalExit=false) {
    const {slot, instrument, order, price, amount, direction, observedDelta, polledQuote} = intent;
    assert.equal(direction,order);
    const sign = order === 'buy' ? 1 : -1;
    const quotes = slot === 'option' ? frame.optionBook : frame.futureBook;
    const execPrice = order === 'buy' ? quotes.ask : quotes.bid;
    const execSize = order === 'buy' ? quotes.asksize : quotes.bidsize;
    if (slot === 'option') {
      assert.equal(instrument,option);
      assert.equal(amount,quantity);
      const index = sign===1 ? 0 : 2;
      assert.equal(frame.optionDepth[index],execPrice);
      assert.equal(frame.optionDepth[index+1],execSize);
      if (execPrice === null || execSize < amount || sign*(execPrice-price) > epsilon) {
        refusals.push({slot,order,price,amount,execPrice,execSize,submitted:samples[poll].time,arrival:frame.time});
        return;
      }
      assert.ok(sign > 0 ? optionSize < epsilon : optionSize >= amount-epsilon);
      const fee = amount*Math.min(optionCommission,0.125*execPrice);
      optionCash -= sign*amount*execPrice;
      optionSize += sign*amount;
      optionFees += fee;
      fees += fee;
      if (sign > 0) entry = execPrice;
      else exit = execPrice;
      fills.push({slot,order,price:execPrice,amount,fee,submit:samples[poll].time,time:frame.time,quote_source_time:quotes.receive,venue_quote_time:quotes.venue,displayed_size:execSize,fee_cap:0.125*execPrice,explicitExternalExit:false});
    } else {
      assert.equal(instrument,future);
      assert.equal(price,-1);
      assert.equal(amount%10,0);
      assert.ok(explicitExternalExit ? amount>=10 : amount>10);
      assert.ok(execPrice > 0);
      if (execSize < amount) throw Error('Top-of-book future quantity insufficient in fixed scenario');
      perpReciprocal += sign*amount/execPrice;
      perpUSD += sign*amount;
      const fee = futureFee*amount/execPrice;
      fees += fee;
      perpFees += fee;
      if (!explicitExternalExit) seenHedge = true;
      fills.push({slot,order,price:execPrice,amount,fee,submit:samples[poll].time,time:frame.time,quote_source_time:quotes.receive,venue_quote_time:quotes.venue,displayed_size:execSize,explicitExternalExit,observedDelta:observedDelta??null,polledQuote:polledQuote??null});
    }
  }

  const stub = (slot) => {
    let instrument = null;
    let direction = null;
    const order = (kind, price, amount) => {
      const frame = samples[poll];
      const polledQuote = kind==='buy' ? frame.futureBook.ask : frame.futureBook.bid;
      queued.push({slot,instrument,direction,order:kind,price,amount,observedDelta:ntd(frame),polledQuote});
    };
    return {
      GetName: () => 'Futures_Deribit',
      GetLabel: () => slot,
      SetBase: () => {throw Error('Production flag cannot set remote base');},
      IO: (api,method,url,p) => {
        assert.equal(api,'api');
        assert.equal(method,'GET');
        assert.equal(url,'/api/v2/private/get_positions');
        assert.equal(p,'currency=BTC&kind='+slot);
        return {result:[]};
      },
      SetCurrency: (value) => assert.equal(value,'BTC_USD'),
      GetAccount: () => {
        assert.equal(slot,'option');
        return {Info:{result:{delta_total:ntd(samples[poll])}}};
      },
      SetContractType: (value) => {instrument = value;},
      SetDirection: (value) => {direction = value;},
      Buy: (price, amount) => order('buy', price, amount),
      Sell: (price, amount) => order('sell', price, amount),
    };
  };

  const sourceGlobals = {
    exchanges:['option','future'].map(stub),
    isResetLog:true, isTestNet:false, testNetBase:'https://test.deribit.com', hedgeDeltaStep:1,
    _: {each:(xs,f)=>xs.forEach(f),contains:(xs,x)=>xs.includes(x)},
    LogReset:() => {},
    Log:() => {},
    HttpQuery:(url) => {
      const u = new URL(url);
      assert.equal(u.origin,BASE);
      assert.equal(u.pathname,'/api/v2/public/get_book_summary_by_currency');
      assert.equal(u.searchParams.get('currency'),'BTC');
      const f = samples[poll];
      const optionRows = [{instrument_name:option,ask_price:f.optionBook.ask,bid_price:f.optionBook.bid,mark_price:f.optionMark,underlying_price:f.optionUnderlying}];
      const futureRows = [{instrument_name:future,ask_price:f.futureBook.ask,bid_price:f.futureBook.bid}];
      const kind = u.searchParams.get('kind');
      assert.ok(kind === 'future' || kind === 'option');
      return JSON.stringify({result:kind==='option' ? optionRows : futureRows});
    },
    GetCommand:() => {
      if (poll===0) return `setContractType:${option}`;
      if (poll===1 && threshold!==1) {
        thresholdsSeen.push(threshold);
        return `setHedgeDeltaStep:${threshold}`;
      }
      if (poll===2) return `buyOption:${samples[poll].optionBook.ask},${quantity}`;
      if (poll===optionClosePoll && optionSize>0) return `sellOption:${samples[poll].optionBook.bid},${quantity}`;
      return null;
    },
    LogStatus:() => {},
    _D:() => new Date(samples[poll].time/1000).toISOString(),
    _N:(x,p) => {
      assert.equal(p,-1);
      const y = Math.trunc(x/10)*10;
      quantizedTicks.push([samples[poll].time,x,y]);
      return y;
    },
    Sleep:(ms) => {
      assert.equal(ms,10000);
      const frame = samples[poll];
      advanceFunding(frame);
      updateValuation(frame);
      const currentDelta = ntd(frame);
      if (optionSize>0) {
        largestAbsoluteDeltaDuringHolding=Math.max(largestAbsoluteDeltaDuringHolding,Math.abs(currentDelta));
        if (seenHedge) peakDeltaAfterFirstHedge=Math.max(peakDeltaAfterFirstHedge,Math.abs(currentDelta));
      }
      pollStats.push([frame.time,currentDelta,optionSize,perpUSD]);
      const fillFrame = fillFrames[poll];
      if (queued.length>0 || poll===samples.length-1) {
        advanceFunding(fillFrame);
        for (const a of queued.splice(0)) fill(a,fillFrame);
        updateValuation(fillFrame);
      }
      if (poll===2 && entry===null) runUnableToOpen=true;
      if (!nativeExit && poll===samples.length-1 && perpUSD!==0) {
        preManualNetDelta=ntd(fillFrame);
        fill({slot:'future',instrument:future,order:perpUSD>0?'sell':'buy',direction:perpUSD>0?'sell':'buy',price:-1,amount:Math.abs(perpUSD)},fillFrame,true);
        updateValuation(fillFrame);
      }
      if (++poll===samples.length) throw stop;
    },
  };
  const context = vm.createContext(sourceGlobals,{codeGeneration:{strings:false,wasm:false}});
  assert.throws(()=>sourceScript.runInContext(context,{timeout:15000}),error=>error===stop);
  const ttl = fillFrames.at(-1);
  const complete = entry!==null && exit!==null && Math.abs(optionSize)<epsilon && perpUSD===0;
  const ndf = optionCash+perpReciprocal;
  const accountMarkAtBoundary = initialBTC+optionCash+optionSize*ttl.optionMark+perpReciprocal-perpUSD/ttl.futureMark+funding-fees;
  return {
    date:fixture.date,threshold,latency_microseconds:latency,future_taker_fee_rate:futureFee,
    option_commission_rate:optionCommission,capital_btc:initialBTC,poll_count:poll,
    case_closed:complete,entry_missing:runUnableToOpen,
    hold_and_exit:nativeExit ? "Native option Sell command two polls before horizon, then the unchanged source continues to hedge remaining declared exposure. Any remaining perpetual position is preserved." : "0.1 BTC option, via original commands; trading timeline ends at fixed clock by original option sell command plus external perpetual flatten",
    option_close_command_poll: optionClosePoll, residual_option_size:optionSize,residual_perpetual_usd:perpUSD,scope_boundary_native_futures_only:nativeExit,
    source_hedge_fills:fills.filter(x=>x.slot==='future'&&!x.explicitExternalExit).length,
    gross_option_pnl_btc:complete?optionCash:null,gross_perp_pnl_btc:complete?perpReciprocal:null,
    gross_combined_bbo_pnl_btc:complete?ndf:null,total_exchange_fee_btc:fees,option_fee_btc:optionFees,perp_fee_btc:perpFees,
    after_fee_before_funding_btc:complete?ndf-fees:null,
    signed_perp_funding_credit_btc:funding,
    net_pnl_btc:complete?ndf-fees+funding:null,
    marked_equity_at_final_btc:accountMarkAtBoundary,
    marked_drawdown_btc:drawdownBTC,marked_drawdown_equity_frac:drawdownOfEquity,
    largest_abs_delta_while_option_held_btc:largestAbsoluteDeltaDuringHolding,
    largest_abs_delta_after_first_hedge_while_option_held_btc:seenHedge?peakDeltaAfterFirstHedge:null,
    pre_external_flatten_delta_btc:preManualNetDelta,most_conservative_margin_headroom_btc:minimumMarginHeadroom,
    fills,refusals,quantizedTicks,source_threshold_parameter_commands:thresholdsSeen,
  };
}

const extended = process.argv.includes('--full-day');
const output = root + (nativeExit ? (extended ? '/deribit-production-native-extended245.json' : '/deribit-production-native-control245.json') : (extended ? '/deribit-production-extended245.json' : '/deribit-production-control245.json'));
const bundles = dates.map(day=>{
  const f = path.join(root,`${extended?'causal-extended':'causal-fixture'}-${day}.json`);
  return [JSON.parse(fs.readFileSync(f)),sha(fs.readFileSync(f))];
});
const config = [
  {threshold:thresholdBound,latency:100000,futureFee:primaryFutureFee},
  {threshold:thresholdBound,latency:250000,futureFee:primaryFutureFee},
  {threshold:1,latency:100000,futureFee:primaryFutureFee},
  {threshold:0.0005,latency:100000,futureFee:primaryFutureFee},
  {threshold:0.00025,latency:100000,futureFee:primaryFutureFee},
  {threshold:thresholdBound,latency:100000,futureFee:sensitivityFutureFee},
];
const results = [];
for (const [market,checksum] of bundles){
  const tests=[];
  for (const c of config) {
    try {tests.push(replay(market,c));}
    catch (e) {tests.push({date:market.date,...c,case_closed:false,replay_blocker:String(e)});}
  }
  results.push({date:market.date,causal_fixture_sha256:checksum,market:market.source_captures,funding_agreement_hourly:market.selected_funding_hour_checks,tests});
}
const report = {schema:'Deribit source exact execution on three declared public market samples with disclosed account and schedule choices',source:{source_md_sha256:sha(raw),source_js_sha256:sha(source)},results};
const rendered = JSON.stringify(report,null,2)+'\n';
if(process.argv.includes('--verify')) assert.equal(fs.readFileSync(output,'utf8'),rendered);
else fs.writeFileSync(output,rendered);
for(const d of results) for(const s of d.tests) console.log(d.date,s.threshold,s.latency_microseconds??s.latency,s.source_hedge_fills,s.net_pnl_btc,s.replay_blocker??s.refusals.length);
console.log(sha(rendered));
