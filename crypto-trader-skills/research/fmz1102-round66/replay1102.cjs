'use strict';
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const zlib=require('node:zlib');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const read=n=>fs.readFileSync(path.join(__dirname,n));
const digest=s=>crypto.createHash('sha256').update(s).digest('hex');
const data=JSON.parse(zlib.gunzipSync(read('input1102.json.gz')));
const author=JSON.parse(read('author-evidence.json'));
const markdown=read('1102.md').toString('utf8');
const code=markdown.match(/^\x60{3} javascript\r?\n([\s\S]*?)^\x60{3}\s*$/m)[1].replace(/\r\n/g,'\n').trimEnd();
assert(digest(markdown)==='4cfa2c92bdaf900a845976e63fb4c91824b223a2f7850cabd85d4a70cd237b7b');
assert(author.arguments.CoinSymbol==='BTC' && author.same_source_after_trailing_whitespace);
const T0=data.scope_start_us,END=data.scope_end_us;
const policy={madeFee:.0001, closeReserve:.0006, leverage:1, priceLimit:.03, freshQuoteAge:1000000};
const latencies=(process.argv[3]||'50,100,200').split(',').map(Number);
const matching=(process.argv[4]||'strict');
assert(['strict','queue'].includes(matching));
const out=process.argv[2]||'receipt1102.json.gz';
class End extends Error {}

function simulate(ms) {
  const api=ms*1000;
  let now=T0-30_000_000;
  let qIndex=0,bIndex=0,tIndex=0,mIndex=0;
  let latestQ=null, latestM=null, snapshotAt=0;
  let bids=new Map(data.book_before_warmup.bid),asks=new Map(data.book_before_warmup.ask);
  let buyBest=null,sellBest=null;
  const allOrders=new Map(),active=new Map();
  const requests=[], fills=[], polls=[], decisions=[], control=[], ledger=[];
  let wallet=data.boot_wallet_btc, positionSize=0, positionEntry=0, realized=0, aggregateFee=0;
  let peak=wallet, dd=0, maxMargin=0,safe=wallet;
  let lastLogProfit=null,saved=null;
  let unsimulatedCompetitivePrints=0, passedFills=0, resnaps=0;
  let seed;

  function deepBest() {
    if (buyBest===null) buyBest=Math.max(...bids.keys());
    if (sellBest===null) sellBest=Math.min(...asks.keys());
    assert(buyBest>0 && sellBest>buyBest && Number.isFinite(sellBest), [now,buyBest,sellBest]);
    return [buyBest,sellBest];
  }
  function setLevel(bank,best,p,q,side) {
    if (q) bank.set(p,q);
    else bank.delete(p);
    if (q && best!==null && (side===1?p>best:p<best)) return p;
    if (!q && best===p) return null;
    return best;
  }
  function mark() {
    assert(latestM && latestM[0]<=now && now-latestM[0]<10_000_000);
    const p=latestM[3], equity=wallet+(positionSize?positionSize*(1/positionEntry-1/p):0);
    const resting=[...active.values()].reduce((a,o)=>a+(o.remaining/o.limit),0);
    const required=(Math.abs(positionSize)/p+resting)/policy.leverage*(1+policy.closeReserve);
    maxMargin=Math.max(maxMargin,required);
    safe=Math.min(safe,equity-required);
    peak=Math.max(peak,equity);
    dd=Math.max(dd,(peak-equity)/peak);
    assert(equity>required);
    return {time:now,mark:p,equity,margin:required,realized,wallet,size:positionSize,entry:positionEntry};
  }
  function fill(o, qty, trade) {
    const price=o.limit;
    const same=!positionSize || Math.sign(positionSize)===o.side;
    const prevSize=positionSize, prevEntry=positionEntry;
    const closeQty=same?0:Math.min(Math.abs(positionSize),qty);
    const r=closeQty?closeQty*Math.sign(positionSize)*(1/positionEntry-1/price):0;
    const fee=qty/price*policy.madeFee;
    if (same) {
      positionEntry=(Math.abs(positionSize)+qty)/((positionSize?Math.abs(positionSize)/positionEntry:0)+qty/price);
    } else if(qty>Math.abs(positionSize)) positionEntry=price;
    positionSize+=qty*o.side;
    if (!positionSize) positionEntry=0;
    assert(Number.isFinite(r));
    wallet+=r-fee;
    realized+=r;
    aggregateFee+=fee;
    o.remaining-=qty;
    o.status=o.remaining?'PartiallyFilled':'Filled';
    if (!o.remaining) active.delete(o.id);
    fills.push({id:o.id,side:o.side,qty,price,old_pos:prevSize,old_entry:prevEntry,closed_qty:closeQty,
      gross:r,fee,public_trade:trade,ex_submission_us:o.accepted,remaining:o.remaining,net:r-fee});
    passedFills+=qty;
    ledger.push(mark());
  }

  function onTrade(trade) {
    const [visible,ex,,side,p,q]=trade;
    for (const o of active.values()) {
      if (side===o.side || ex<=o.accepted || visible<o.accepted) continue;
      if ((o.side===1 && p<o.limit*2) || (o.side===-1 && p>o.limit*2)) {
        fill(o,Math.min(q,o.remaining),trade);
        continue;
      }
      if (p===o.limit*2) {
        unsimulatedCompetitivePrints++;
        if (matching==='queue' && o.visibleQueueAtSubmit!==null) {
          const usable=Math.max(0,q-o.ahead);
          o.ahead=Math.max(0,o.ahead-q);
          if (usable) fill(o,Math.min(o.remaining,usable),trade);
        }
      }
    }
  }
  function advance(target) {
    if(target>END) throw new End();
    assert(target>=now);
    while (true) {
      const q=data.quotes[qIndex], b=data.book[bIndex], t=data.trades[tIndex], markRow=data.mark_prices[mIndex];
      const at=Math.min(q?.[0]??Infinity,b?.[0]??Infinity,t?.[0]??Infinity,markRow?.[0]??Infinity);
      if (at>target) break;
      now=at;
      if (markRow?.[0]===at) {latestM=markRow; mIndex++;if(seed) ledger.push(mark());continue;}
      if (b?.[0]===at) {
        const [, , , restart, side, p, qty]=b;
        if(restart){
          bids=new Map(); asks=new Map();buyBest=null;sellBest=null;snapshotAt=at;resnaps++;
          for(const order of active.values()) {order.visibleQueueAtSubmit=null;order.ahead=Infinity;}
        }
        if(side===1)buyBest=setLevel(bids,buyBest,p,qty,side);
        else sellBest=setLevel(asks,sellBest,p,qty,side);
        bIndex++;
        continue;
      }
      if (q?.[0]===at) {latestQ=q;qIndex++;continue;}
      tIndex++;
      onTrade(t);
    }
    now=target;
  }
  function apiClock(method,route,args) {
    const sent=now;
    advance(now+api);
    requests.push({sent,at:now,method,route,args});
  }
  const openRows=()=>[...active.values()].map(o=>({Id:o.id,order_id:o.id,qty:o.qty,cum_exec_qty:o.qty-o.remaining,
                                  price:o.limit,side:o.side===1?'Buy':'Sell',order_status:o.status}));
  function getMarket() {
    assert(latestQ && latestQ[0]<=now && now-latestQ[0]<=policy.freshQuoteAge);
    return {bid_price:(latestQ[3]/2).toString(),ask_price:(latestQ[4]/2).toString()};
  }
  function cancel(id) {
    apiClock('CANCEL','FMZ.CancelOrder',{id});
    const o=allOrders.get(id);
    assert(o);
    if(active.has(id)){
      active.delete(id);
      o.status='Cancelled';
      o.canceled_us=now;
      return true;
    }
    return false;
  }
  function make(args) {
    const side=args.side==='Buy'?1:-1;
    assert(args.side==='Buy'||args.side==='Sell');
    assert(args.order_type==='Limit' && args.time_in_force==='PostOnly');
    const price=Number(args.price),qty=Number(args.qty);
    assert(price>0 && Number.isInteger(price) && qty>0 && Number.isInteger(qty));
    const [bid,ask]=deepBest();
    const quote=getMarket();
    // Both sources are causal. WebSocket BBO need not be simultaneously refreshed.
    const bDiff=Math.abs(bid/2-Number(quote.bid_price)),aDiff=Math.abs(ask/2-Number(quote.ask_price));
    assert(bDiff<25 && aDiff<25,[now,bid,ask,quote.bid_price,quote.ask_price]);
    const priceLimitCenter=(Number(quote.bid_price)+Number(quote.ask_price))/2;
    const crosses=side===1 ? price*2>=ask : price*2<=bid;
    const outside=Math.abs(price-priceLimitCenter)/priceLimitCenter>policy.priceLimit;
    const sideDepth=side===1?bids:asks;
    const listed=side===1?price*2>=Math.min(...sideDepth.keys()):price*2<=Math.max(...sideDepth.keys());
    const ahead=listed?sideDepth.get(price*2)||0:null;
    const id='sim-'+(allOrders.size+1);
    const order={id,side,qty,limit:price,remaining:qty,accepted:now,status:'New',
      observed_bbo:[bid/2,ask/2],quote_bbo:quote,bbo_delta:[bDiff,aDiff],visibleQueueAtSubmit:ahead,ahead:ahead??Infinity,
      snapshotAt,rejectedPriceRange:outside,postOnlyCross:crosses,observed_book_index:bIndex-1};
    allOrders.set(id,order);
    if (outside) {
      order.status='Rejected';
      return {ret_code:1};
    }
    if(crosses) order.status='Cancelled';
    else active.set(id,order);
    decisions.push({...order});
    ledger.push(mark());
    return {ret_code:0,result:{order_id:id,order_status:order.status}};
  }
  function market(type,method,route,params) {
    assert(type==='api');
    const args=Object.fromEntries(new URLSearchParams(params));
    apiClock(method,route,args);
    if (route==='/v2/private/wallet/balance'&&method==='GET') {
      assert(args.coin==='BTC');
      return {ret_code:0,result:{BTC:{wallet_balance:wallet}}};
    }
    assert(args.symbol==='BTCUSD');
    if(route==='/v2/private/position/list'&&method==='GET')return {ret_code:0,result:{entry_price:positionEntry,
      size:Math.abs(positionSize),side:positionSize<0?'Sell':positionSize>0?'Buy':'None'}};
    if(route==='/v2/public/tickers'&&method==='GET')return {ret_code:0,result:[getMarket()]};
    if(route==='/v2/private/order'&&method==='GET'){
      if (!args.order_id) return {ret_code:0,result:openRows()};
      const o=allOrders.get(args.order_id);
      assert(o);
      return {ret_code:0,result:{order_status:o.status,price:o.limit,qty:o.qty,side:o.side===1?'Buy':'Sell'}};
    }
    assert(route==='/v2/private/order/create'&&method==='POST');
    return make(args);
  }


  // Set one public quote-defined allocation at the predeclared start.
  advance(T0);
  const bbo=getMarket();
  positionEntry=(parseInt(bbo.bid_price)+parseInt(bbo.ask_price))/2;
  const slope=(author.arguments.EndPositionRate-author.arguments.StartPositionRate)/(author.arguments.StartPrice-author.arguments.EndPrice);
  const intercept=author.arguments.EndPositionRate-author.arguments.StartPrice*slope;
  const bounded=Math.max(author.arguments.StartPrice,Math.min(author.arguments.EndPrice,positionEntry));
  const btcTarget=bounded*slope+intercept;
  assert(btcTarget>0 && btcTarget<1);
  positionSize=-Math.round((1-btcTarget)*wallet*positionEntry);
  seed={start_wallet_btc:wallet,seed_entry_price:positionEntry,short_usd_qty: -positionSize,base_asset_share:btcTarget,
        quote:[...latestQ],absolute_mark_pnl_is_from_initial_equity:null};
  seed.absolute_mark_pnl_is_from_initial_equity=mark().equity;
  peak=seed.absolute_mark_pnl_is_from_initial_equity;
  dd=0;
  const ctx=vm.createContext({
    ...author.arguments,
    Date:class extends Date {
      constructor(...args){super(...(args.length?args:[Math.floor(now/1000)]));}
      static now(){return Math.floor(now/1000);}
    },
    Chart:()=>({reset(){},add(){}}),
    Log(){},LogReset(){},LogVacuum(){},LogProfitReset(){},
    LogProfit(v){lastLogProfit=v;},
    LogStatus(v){
      if (v) polls.push({time:now,state:saved?{buy:saved.buyAmount,sell:saved.sellAmount}:null,reported:lastLogProfit});
    },
    GetCommand:()=>null,
    _CDelay(v){assert(v===2000);},
    _C(fn){return fn();},
    _N(x,n){return Number(Number(x).toFixed(n));},
    _G(k,...args){
      assert(k==='transactionalData');
      if(args.length){
        assert(args.length===1 && args[0].initTime>0);
        saved=JSON.parse(JSON.stringify(args[0]));
        control.push({at:now,ledger:saved});
      }
      return saved?JSON.parse(JSON.stringify(saved)):null;
    },
    Sleep(v){assert(v===3000||v===1000);advance(now+v*1000);ledger.push(mark());},
    exchange:{
      IO:market,
      GetOrders(){apiClock('GET','FMZ.GetOrders',{});return openRows();},
      CancelOrder(id){return cancel(id);},
    },
  },{codeGeneration:{strings:false,wasm:false}});
  vm.runInContext(code,ctx,{filename:'FMZ-365406-exact-source.js',timeout:3000});
  let end=false;
  try{vm.runInContext('main()',ctx,{timeout:120000});}
  catch(err){if(err instanceof End) end=true;else throw err;}
  assert(end && saved && control.length>=1);
  advance(END);
  ledger.push(mark());
  const fit=ledger.at(-1);
  const closed=new Map();
  for(const f of fills){
    if(!f.closed_qty)continue;
    const quantityInClosedFee=f.fee*f.closed_qty/f.qty;
    const close=closed.get(f.id)||{id:f.id,gross:0,fees:0,net:0,size:0,clock:0};
    close.gross+=f.gross;
    close.fees+=quantityInClosedFee;
    close.net+=f.gross-quantityInClosedFee;
    close.size+=f.closed_qty;
    close.clock=f.public_trade[0];
    closed.set(f.id,close);
  }
  const completed=[...closed.values()];
  const won=completed.filter(x=>x.net>0).length;
  return {delay_ms:ms,matching,seed,requests,decisions,fills,ledger,polls,control,
    summary:{closed_reduction_orders:completed.length,net_wins:won,
      matched_contract_qty:passedFills,rejected_post_only:[...allOrders.values()].filter(o=>o.postOnlyCross).length,
      public_trades_at_pending_order_price:unsimulatedCompetitivePrints,captured_book_resnapshots:resnaps,
      total_maker_fees_btc:aggregateFee,realized_gross_btc:realized,realized_less_all_fees_btc:realized-aggregateFee,
      mark_equity_btc:fit.equity,marked_net_btc:fit.equity-seed.absolute_mark_pnl_is_from_initial_equity,
      marked_dd_ratio:dd,min_collateral_headroom_btc:safe,max_required_margin_btc:maxMargin,
      cutoff_size:positionSize,cutoff_entry:positionEntry,unsettled_orders:active.size,source_boot_and_filled_ledger_writes:control.length},
    closed_order_groups:completed,final_orders:[...allOrders.values()],source_grid:saved};
}
const report={id:1102,source_hash:digest(markdown),body_hash:digest(code),pinned_market_data_sha256:digest(read('input1102.json.gz')),
  scope:[T0,END],published_arguments:author.arguments,trading_policy:policy,results:latencies.map(simulate)};
fs.writeFileSync(path.join(__dirname,out),zlib.gzipSync(JSON.stringify(report)));
