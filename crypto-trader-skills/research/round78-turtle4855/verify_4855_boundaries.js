const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = process.argv[2] || '.';
const rawSource = fs.readFileSync(path.join(root, 'pinned.body'));
const pin = '4ab6bfcaef5ef9bae7dba270d7237d94507e360e759b50505dcafc4fc81ae61a';
assert.equal(crypto.createHash('sha256').update(rawSource).digest('hex'), pin);
const body = rawSource.toString('utf8').match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
const program = new vm.Script(body + '\nmain()', {filename: 'original-fmz-4855.js'});
const helperCalls = {};
for (const match of body.matchAll(/\$\.(\w+)\s*\(/g)) helperCalls[match[1]] = (helperCalls[match[1]] || 0) + 1;
assert.deepEqual(helperCalls, {set_params: 1, get_exchange_id: 4, perform_limited_order: 10, get_ChinaTimeString: 1});
assert.equal(body.includes('SetContractType('), false);

function exercise({key, frames, sizing, missingHelper = false, allowFirstOpen = false}) {
  const stop = new Error('controlled diagnostic boundary');
  const context = {Log() {}, LogProfit() {}};
  const callFlow = [], orderCalls = [], roundCalls = [], positions = [];
  let frameIndex = 0;
  let retainedSize = 0;
  let parameters;
  let failure = null;
  const exchange = {
    GetName() {callFlow.push('GetName'); return 'Futures_OKCoin';},
    GetCurrency() {return key.split('_').slice(-2).join('_');},
    GetAccount() {return {Stocks: 8};},
    GetTicker() {return {Last: frames[frameIndex].ask};},
    GetDepth() {return {Asks:[{Price: frames[frameIndex].ask}], Bids:[{Price: frames[frameIndex].bid}]};},
    GetRecords() {return frames[frameIndex].records;},
    SetDirection(direction) {callFlow.push(`SetDirection:${direction}`);},
    GetPosition() {return retainedSize ? [{Amount: retainedSize}] : [];},
  };
  Object.assign(context, {
    exchange,
    _C(method) {return method();},
    _N(number, decimals) {
      roundCalls.push({frame: frameIndex, raw: String(number), decimals});
      return Number.isNaN(number) && sizing === 'zero' ? 0 : Math.round(number);
    },
    TA: {
      ATR() {return [2,2];},
      Highest(list, period, attr) {return Math.max(...list.slice(-period-1,-1).map(item=>item[attr]));},
      Lowest(list, period, attr) {return Math.min(...list.slice(-period-1,-1).map(item=>item[attr]));},
    },
    LogStatus() {},
    Sleep(ms) {
      positions.push({frame:frameIndex, trackedLong:context.positions_duo.length, trackedShort:context.positions_kong.length, exchangeSize:retainedSize, intervalMs:ms});
      frameIndex += 1;
      if (frameIndex === frames.length) throw stop;
    },
  });
  if (!missingHelper) context.$ = {
    set_params(...args) {callFlow.push('set_params'); parameters = JSON.parse(JSON.stringify(args));},
    get_exchange_id() {return key;},
    get_ChinaTimeString() {return 'fixture';},
    perform_limited_order(operation, ex, price, amount, close, product, direction) {
      assert.equal(ex, exchange);
      let returned = 0;
      if (allowFirstOpen && retainedSize === 0 && frameIndex === 0 && !close) {
        retainedSize = 1;
        returned = retainedSize;
      }
      orderCalls.push({frame:frameIndex, operation, price, amount:String(amount), close, product, direction, returned});
      return returned;
    },
  };
  try {program.runInNewContext(context, {timeout:1000});} catch(error) {
    if (error !== stop) failure = {name:error.name, message:error.message};
  }
  return {failure, callFlow, parameters, contractMultipliers:context.contract_min, orderCalls, roundCalls, positions};
}

const witnessMarkets = JSON.parse(fs.readFileSync(path.join(root,'market-branch-witnesses.json'),'utf8'));
const authoredKey = 'Futures_OKCoin_BSV_USD';
const fixed = Array.from({length:51},()=>({Low:99,High:110,Close:104}));
const longFrames = [{ask:98,bid:97,records:fixed},{ask:93,bid:92,records:fixed}];
const shortFrames = [{ask:112,bid:111,records:fixed},{ask:116,bid:115,records:fixed}];
const raw = exercise({key:authoredKey, frames:longFrames, missingHelper:true});
assert.deepEqual(raw.failure,{name:'ReferenceError',message:'$ is not defined'});
assert.deepEqual(raw.callFlow, []);
const venues = {};
for (const asset of ['BTC','ETH']) {
  venues[asset] = {};
  for (const [branch, event] of Object.entries(witnessMarkets[asset].witnesses)) {
    const {quote, records, receive_utc} = event;
    const key = `Futures_OKCoin_${asset}_USD`;
    const frames = [{ask:Number(quote.ask_price),bid:Number(quote.bid_price),records}];
    const propagate = exercise({key,frames,sizing:'preserve'});
    const coerced = exercise({key,frames,sizing:'zero'});
    assert.equal(propagate.failure, null);
    assert.equal(coerced.failure, null);
    assert.deepEqual(propagate.parameters, [{[authoredKey]:2},{[authoredKey]:0},{[authoredKey]:1},{[authoredKey]:0.05},3000,15000]);
    assert.deepEqual({...propagate.contractMultipliers},{[authoredKey]:10});
    assert.equal(propagate.contractMultipliers[key],undefined);
    assert.deepEqual(propagate.roundCalls,[{frame:0,raw:'NaN',decimals:0}]);
    assert.equal(propagate.orderCalls.length,1);
    assert.equal(propagate.orderCalls[0].amount,'NaN');
    assert.equal(coerced.orderCalls[0].amount,'0');
    assert.equal(propagate.orderCalls[0].operation,'buy');
    assert.equal(propagate.orderCalls[0].direction,branch);
    assert.equal(propagate.orderCalls[0].price, branch==='buy'?frames[0].ask:frames[0].bid);
    venues[asset][branch] = {receive_utc,low20:event.lowest20,high20:event.highest20,quote,propagate,coerced};
  }
}
const controlledZeroFill = {};
for (const [direction, frames] of [['buy',longFrames],['sell',shortFrames]]) {
  const out = exercise({key:authoredKey,frames,allowFirstOpen:true});
  const track = direction === 'buy' ? 'trackedLong' : 'trackedShort';
  assert.equal(out.failure,null);
  assert.equal(out.orderCalls[0].returned,1);
  assert.equal(out.orderCalls[0].direction,direction);
  assert.equal(out.orderCalls.at(-1).close,true);
  assert.equal(out.orderCalls.at(-1).returned,0);
  assert.equal(out.orderCalls.at(-1).direction,`close${direction}`);
  assert.equal(out.positions[0][track],1);
  assert.equal(out.positions[1][track],0);
  assert.equal(out.positions[1].exchangeSize,1);
  controlledZeroFill[direction] = out;
}
const result = {pin,helperCalls,authorSetsContractType:false,missingHelper:raw,venues,controlledZeroFill};
fs.writeFileSync(path.join(root,'native-4855-boundaries.json'),JSON.stringify(result,null,2)+'\n');
console.log('Original helper absence, authored dictionaries, archived real-price sizing boundaries, and controlled zero-close local state verified');
