const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');

const root = __dirname;
const file = (name) => fs.readFileSync(path.join(root,name));
const sha = (data) => createHash('sha256').update(data).digest('hex');
const tag = process.argv[2];
const parsed = /^native60-(1256|1257)-(first|repeat)\.json$/.exec(tag);
assert.ok(parsed);
const destination = path.join(root, tag);
process.on('uncaughtException', (error) => {
  fs.writeFileSync(destination + '.error.txt', String(error.stack || error));
  process.exitCode = 1;
});

const jobBody = file('job60.json');
const job = JSON.parse(jobBody);
const p = job[parsed[1]];
assert.equal(sha(p.source), p.source_sha256);
const raw = job.prepared.map((t) => {
  const bytes = file(t.name);
  assert.equal(sha(bytes),t.sha256);
  return JSON.parse(gunzipSync(bytes));
});
const scale = 100000000, atom = BigInt(scale), cashScale = atom * atom;
const step = job.step_us, anchor = job.fx_anchor.mid_quote;
const config = {...p.default_params, rateA:anchor, pricePrecisionA:job.prepared[0].native_price_decimal_places};
assert.equal(config.rateB,1);
const startTick = (job.fx_anchor.cut_us - job.start_us) / step;
assert.ok(Number.isInteger(startTick));
assert.ok(raw.every((r) => r.length === 172800));
const wallets = [
  {coins:job.starting_base_atoms_per_venue, cash:BigInt(Math.floor(job.starting_valuation_quote_each_usdt/anchor * scale)) * atom},
  {coins:job.starting_base_atoms_per_venue, cash:BigInt(job.starting_valuation_quote_each_usdt) * cashScale}
];
const initial = wallets.map((x) => ({...x}));

const directions = ["bids","asks"];
const configs = [{rate:1, price:0, quantity:0}, {rate:1, price:0, quantity:0}];
const active = [[new Map(),new Map()], [new Map(),new Map()]];
const books = [null,null];
const orders = [], fills = [], profitLog = [], storage = new Map();
const counters = {polls:0, workSleeps:0, orderWaits:0, accountReads:[0,0], depthReads:[0,0], orderReads:[0,0], cancel:0, effects:0};
const stop = Symbol('past sample boundary');
let tick = startTick;
let finalReason = 'sample exhausted';
let lastCut = tick - 1;
const now = () => job.start_us + tick * step;
const fee = (cash) => cash * BigInt(job.taker_fee_bps) / 10000n;

function observed() {
  for (let cursor = lastCut + 1; cursor <= tick; cursor++) {
    for (let venue = 0; venue < 2; venue++) {
      const recent = raw[venue][cursor];
      books[venue] = recent;
      if (recent) assert.ok(recent[0] <= job.start_us + cursor * step);
      for (let side = 0; side < 2; side++) {
        const before = active[venue][side];
        const replacement = new Map();
        for (const [p,cap] of (recent ? recent[side+1] : [])) {
          const seen = before.get(p);
          replacement.set(p,seen && cap === seen.cap ? seen : {cap,used:0,revision:recent[0]});
        }
        active[venue][side] = replacement;
      }
    }
  }
  lastCut = tick;
}

function submit(venue, method, declared, size) {
  const setting = configs[venue];
  const pxDecimals = setting.price;
  const qDecimals = setting.quantity;
  const orderTick = 10**(8-pxDecimals);
  const lot = 10**(8-qDecimals);
  const nativeTick = Math.round(Number(job.prepared[venue].native_grid_observed_smallest_common_increment) * scale);
  const priceAtom = Math.floor((declared / setting.rate) * scale + 1e-6);
  const lim = Math.floor(priceAtom / Math.max(orderTick,nativeTick)) * Math.max(orderTick,nativeTick);
  const q = Math.floor((size * scale + 1e-6)/lot) * lot;
  const side = (method === 'Buy') ? 1 : -1;
  assert.ok(lim > 0 && q > 0 && q <= config.maxHedgeAmount * scale + 1);
  const id = orders.length+1;
  const order = {id,venue,side,tick,time:now(),intro:declared,size,lim,q,book_cut:books[venue][0]};
  orders.push(order);
  const wallet = wallets[venue];
  const worst = BigInt(q)*BigInt(lim);
  const eligible = (side===1 ? wallet.cash >= worst + fee(worst) : wallet.coins >= q);
  if (!eligible) {
    finalReason='funding rejected on active order';
    throw stop;
  }
  const visibleSide = side === 1 ? 1 : 0;
  let left = q;
  for (const [price,level] of active[venue][visibleSide]) {
    if ((price - lim)*side > 0) break;
    const matched = Math.min(left,level.cap-level.used);
    if (!matched) continue;
    const value = BigInt(price)*BigInt(matched);
    const charge = fee(value);
    fills.push({id,venue,side,tick,time:now(),price,matched,notional:value,fee:charge,levelRevision:level.revision,capacity:level.cap});
    level.used += matched;
    wallet.cash -= BigInt(side)*value + charge;
    wallet.coins += side*matched;
    assert.ok(wallet.cash >= 0n && wallet.coins >= 0);
    left -= matched;
    if (!left) break;
  }
  if (left) {
    finalReason='visible depth insufficient for an exact complete immediate order';
    throw stop;
  }
  return id;
}

function depth(venue) {
  const current = books[venue];
  if (!current) return null;
  const [received,bid,ask] = current, ratio = configs[venue].rate;
  function view(rows) {return rows.map(([p,q]) => ({Price:p/scale*ratio,Amount:q/scale}));}
  return {Time:Math.floor(received/1000),Bids:view(bid),Asks:view(ask)};
}

const exchanges = configs.map((cfg,venue) => ({
  SetRate(rate) {
    assert.equal(venue,0);
    assert.equal(rate,anchor);
    cfg.rate = rate;
  },
  SetPrecision(price,quantity) {
    assert.equal(price,venue===0?config.pricePrecisionA:config.pricePrecisionB);
    assert.equal(quantity,3);
    cfg.price = price;
    cfg.quantity = quantity;
  },
  GetName: () => venue===0?'OKEX':'Huobi',
  GetAccount() {
    counters.accountReads[venue] += 1;
    return {Balance:Number(wallets[venue].cash)/Number(cashScale)*cfg.rate,
      Stocks:wallets[venue].coins/scale, FrozenBalance:0, FrozenStocks:0};
  },
  GetOrders() { counters.orderReads[venue] += 1; return []; },
  CancelOrder() { counters.cancel += 1; assert.fail('All paired execution requires no resting orders'); },
  Buy(p,q) {return submit(venue,'Buy',p,q);},
  Sell(p,q) {return submit(venue,'Sell',p,q);},
  Go(key,...args) {
    if (key === 'GetDepth') {
      counters.depthReads[venue] += 1;
      return {wait:() => depth(venue)};
    }
    assert.ok(key==='Buy'||key==='Sell');
    const start = tick, id = submit(venue,key,...args);
    return {wait() {
      assert.equal(tick,start+1);
      counters.orderWaits += 1;
      return id;
    }};
  }
}));
class HistoricalDate extends Date {
  constructor(...args) {super(...(args.length ? args:[now()/1000]));}
}
const context = {
  ...config, exchanges, Date:HistoricalDate, _D:() => now(), _C:(fn,...args) => fn(...args),
  _G(key,...args) {
    assert.equal(key,'initAccs');
    if (args.length) storage.set(key,args[0]);
    return storage.get(key) || null;
  },
  _: {each: (items, fn) => items.forEach(fn), reduce:(items,fn,seed) => items.reduce(fn,seed)},
  $: {PlotHLine(){}, PlotLine(){}},
  GetCommand: () => null,
  Log() {}, LogStatus() {counters.polls += 1;},
  LogProfit(...args) {profitLog.push({time:now(),args});},
  Sleep(ms) {
    assert.ok(ms===500 || ms===1000);
    counters.workSleeps += (ms===500);
    tick += ms/500;
    if (tick >= raw[0].length) throw stop;
    observed();
  },
};
observed();
try {
  vm.runInNewContext(p.source+'\nmain()',context,{
    filename:'pinned-'+parsed[1]+'.js',timeout:120000,contextCodeGeneration:{strings:false,wasm:false}
  });
  assert.fail('Expected bounded clock or explicit execution barrier');
} catch(error) { if (error !== stop) throw error; }

const result={strategy:Number(parsed[1]), init:initial, final:wallets, config,
  source_sha256:p.source_sha256, job_sha256:sha(jobBody), host_sha256:sha(file(path.basename(__filename))),
  startTick, lastTick:tick, now:now(), finalReason, orders, fills, profitLog, counters};
fs.writeFileSync(destination,JSON.stringify(result,(_,value)=>typeof value==='bigint'?value.toString():value)+'\n');
