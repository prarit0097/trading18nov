const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const scratch = path.resolve(process.argv[2] ?? __dirname);
const evidence = JSON.parse(fs.readFileSync(path.join(scratch, 'source-receipts.json')));
const hash = input => createHash('sha256').update(input).digest('hex');
const evidenceFiles = [];
function readEvidence(name, digest) {
  const receipt = evidence.find(row => row.name === name);
  assert.equal(receipt.status, 200, name);
  const body = fs.readFileSync(path.join(scratch, name + '.body'));
  assert.equal(hash(body), digest, name);
  assert.equal(receipt.sha256, digest, name);
  assert.equal(receipt.size, body.length, name);
  evidenceFiles.push(receipt);
  return body.toString('utf8');
}
const turtleGuide = readEvidence('turtle-guide', '79232bfb678a0c883e3000c64606072355b8d330de464091d334b0767e84b7ae');
const calendarGuide = readEvidence('calendar-guide', 'b5b4995c651096a301d18d2a0218a9e9bd9db2e3f4dfe9f0087fab011bc4b7bf');
assert.match(turtleGuide, /定价单调整价格的单位。对于未能完全成交的定价单，程序会尝试调整定价单的价格/);
assert.match(turtleGuide, /订单等待时间。每个定价单的等待时间/);
assert.match(calendarGuide, /price_step:\s*定价单调整量/);
assert.match(calendarGuide, /max_wait_order:\s*订单等待时间/);

function readProgram(name, documentHash, executableHash) {
  const source = readEvidence(name + '-source', documentHash).replaceAll('\r\n', '\n');
  const fences = [...source.matchAll(/\x60{3}\s*(?:javascript|js)?\s*([\s\S]*?)\x60{3}/g)];
  const code = fences.reduce((a, b) => a[1].length > b[1].length ? a : b)[1];
  assert.equal(hash(code), executableHash, name);
  return new vm.Script(code + '\nmain();', {filename: name + '.js'});
}
const turtle = readProgram('turtle', '22740bfa99e8dc60efbbd180b198d2c52bbc4e67d1e049ff5f6712036f5283fc',
  'ef1ea54d6ce0e18ac43e4ee56d5a6f2716828014d6ef5107aacd377af47304b7');
const calendar = readProgram('calendar', '5044248b66043677fae9bb069999c978d0f96360939e4f6914cffcb9c398a36b',
  'c3025ac822b8e3cf28765ab87fde138adb307c7b6237d8b63684456e196578a7');
const STOP = Symbol('offline fixture complete');
function run(program, env) {
  const context = vm.createContext(env, {codeGeneration: {strings:false, wasm:false}});
  assert.throws(() => program.runInContext(context, {timeout: 1000}), error => error === STOP);
}
const depth = (bid, ask) => ({Bids:[{Price:bid}], Asks:[{Price:ask}]});
const silent = () => {};
const getPosition = (type, amount, price, contractType) => ({Type:type, Amount:amount, Price:price, ContractType:contractType});
function format(value) { return Number(value.toFixed(2)); }

function turtleStop(side) {
  const isLong = side === 'buy';
  const key = isLong ? 'positions_duo' : 'positions_kong';
  const books = isLong ? [depth(97.95,98),depth(93.05,93.1),depth(93,93.05)]
    : [depth(110,110.05),depth(114.90,114.95),depth(114.95,115)];
  const submittedPrice = isLong ? 98 : 110;
  let retryStep;
  let direction;
  let fillPrice;
  let poll = 0;
  let quantity = 0;
  const orders = [];
  const tracking = [];
  const env = {
    Freeze: undefined, Log:silent, LogProfit:silent, LogStatus:silent,
    _C(method, ...args){return method(...args);}, _N(value){return Math.round(value);},
    TA:{
      ATR(){return [2,2];},
      Highest(_, count){return count === 20 ? 110 : 108;},
      Lowest(_, count){return count === 20 ? 98 : 100;},
    },
    Sleep(ms) {
      assert.equal(ms,3000);
      tracking.push({poll, tracked: env[key].map(x => ({
        amount:x.amount, price:x.price, stoploss_price:x.stoploss_price, stopwin_price:x.stopwin_price,
      })), venue_quantity:quantity});
      if (++poll === books.length) throw STOP;
    },
    exchange:{
      GetName(){return 'Futures_OKCoin';},
      GetCurrency(){return 'BSV_USD';},
      GetAccount(){return {Stocks:8};},
      GetTicker(){return {Last:100};},
      GetDepth(){return books[poll];},
      GetRecords(){return Array.from({length:51}, () => ({Close:100}));},
      GetPosition(){return quantity ? [getPosition(isLong ? 0 : 1,quantity,fillPrice,'this_week')] : [];},
      SetDirection(value){direction = value;},
    },
    $:{
      set_params(_price, _quantity, _minimum, adjustment, retryWait, orderWait){
        retryStep = adjustment.Futures_OKCoin_BSV_USD;
        assert.deepEqual([retryStep,retryWait,orderWait],[0.05,3000,15000]);
      },
      get_exchange_id(){return 'Futures_OKCoin_BSV_USD';},
      get_ChinaTimeString(){return 'offline fixture';},
      perform_limited_order(_verb, _exchange, price, requested, force, _market, expectedDirection){
        assert.equal(direction, expectedDirection);
        let filled = 0;
        if (poll === 0 && direction === side) {
          assert.equal(price,submittedPrice);
          fillPrice = format(price + (isLong ? retryStep : -retryStep));
          quantity = filled = 4;
        }
        if (direction.startsWith('close')) {
          assert.equal(requested,quantity);
          filled = quantity;
          quantity = 0;
        }
        orders.push({poll, direction, price, requested, force, fixture_filled:filled});
        return filled;
      },
    },
  };
  run(turtle, env);
  const first = tracking[0].tracked[0];
  assert.equal(first.price,submittedPrice);
  assert.equal(first.stoploss_price,submittedPrice + (isLong ? -5 : 5));
  const fillBasedStop = format(fillPrice + (isLong ? -5 : 5));
  const testedQuote = isLong ? books[1].Bids[0].Price : books[1].Asks[0].Price;
  assert.equal(testedQuote,fillBasedStop);
  assert.ok(isLong ? testedQuote > first.stoploss_price : testedQuote < first.stoploss_price);
  assert.equal(tracking[1].venue_quantity,4);
  assert.equal(tracking[2].venue_quantity,0);
  assert.deepEqual(orders.filter(x=>x.direction.startsWith('close')).map(x=>x.poll),[2]);
  return {side, retry_step:retryStep, fixture_fill_price:fillPrice, fill_based_stop:fillBasedStop,
    initial_quote_based_stop:first.stoploss_price, intervening_quote:testedQuote, local_close_poll:2,
    position_trace:tracking, helper_calls:orders};
}

const roles = ['this_week','next_week','quarter'];
function calendarLeg(branch, delay) {
  const isOpen = branch === 'open';
  const bidAsk = isOpen ? [depth(99.9,100),depth(103,103.1),depth(100,100.1)]
    : [depth(100,100.1),depth(100,100.1),depth(100,100.1)];
  const laterNextWeek = isOpen ? depth(102.5,102.6) : depth(100.5,100.6);
  const currentDepth = role => role === 'next_week' && tick >= 500 ? laterNextWeek : bidAsk[roles.indexOf(role)];
  const chronology = [];
  let tick = 0;
  let contract;
  let direction;
  let quotesRead = 0;
  const env = {
    PD_LONG:0, PD_SHORT:1, PERIOD_H1:3600,
    Log:silent, LogProfit:silent, LogStatus:silent,
    _C(method,...args){return method(...args);},
    TA:{MA(records, length){assert.equal(length,30);return [records.at(-1).Close];}},
    Sleep(ms){assert.equal(ms,3000);throw STOP;},
    exchange:{
      SetMarginLevel(level){assert.equal(level,10);},
      GetName(){return 'Futures_OKCoin';},
      GetCurrency(){return 'BSV_USD';},
      GetOrders(){return [];},
      SetContractType(role){assert.ok(roles.includes(role)); contract = role;},
      GetDepth(){
        const book = currentDepth(contract);
        chronology.push({ms:tick, event:'caller_depth', contract, bid:book.Bids[0].Price, ask:book.Asks[0].Price});
        quotesRead++;
        return book;
      },
      GetRecords(period){assert.equal(period,3600);return Array.from({length:51}, () => ({Close:100}));},
      GetPosition(){return isOpen ? [] : [getPosition(0,4,100,'this_week'),getPosition(1,4,103,'next_week')];},
      SetDirection(value){direction = value;},
    },
    $:{
      set_params(_price, _quantity, _minimum, adjustment, retryWait, orderWait) {
        assert.deepEqual([adjustment.Futures_OKCoin_BSV_USD,retryWait,orderWait],[0.05,3000,10000]);
      },
      retry_get_account(){return {Stocks:10,Info:{info:{
        bsv:{account_rights:10,keep_deposit:1,profit_real:0,profit_unreal:0,risk_rate:11},
      }}};},
      get_exchange_id(){return 'Futures_OKCoin_BSV_USD';},
      get_ChinaTimeString(){return 'offline fixture';},
      perform_limited_order(verb, _exchange, price, quantity, force, _market, expectedDirection){
        assert.equal(direction,expectedDirection);
        if (contract === 'this_week') {
          assert.equal(force,false);
          assert.equal(direction,isOpen ? 'buy' : 'closebuy');
          chronology.push({ms:tick,event:'first_helper_invoked',contract,direction,verb,price,quantity,force});
          tick += delay;
          chronology.push({ms:tick,event:'first_helper_returns',fixture_reported_quantity:4});
          return 4;
        }
        assert.equal(contract,'next_week');
        assert.equal(force,true);
        assert.equal(direction,isOpen ? 'sell' : 'closesell');
        assert.equal(quotesRead,3);
        assert.equal(quantity,4);
        const book = currentDepth(contract);
        const expectedTop = isOpen ? book.Bids[0].Price : book.Asks[0].Price;
        chronology.push({ms:tick,event:'second_helper_invoked',contract,direction,verb,price,quantity,force,
          fixture_arrival_top:expectedTop, initial_limit_marketable:isOpen ? price <= expectedTop : price >= expectedTop});
        return 0;
      },
    },
  };
  run(calendar,env);
  const order = chronology.at(-1);
  assert.equal(order.event,'second_helper_invoked');
  assert.equal(order.ms,delay);
  assert.equal(order.price,isOpen ? 103 : 100.1);
  assert.equal(order.initial_limit_marketable,delay === 0);
  return {branch, first_helper_delay_ms:delay, chronology};
}

const turtleCases = ['buy','sell'].map(turtleStop);
const calendarCases = ['open','close'].flatMap(branch => [0,1000].map(delay=>calendarLeg(branch,delay)));
const evidenceReport = {
  strategy_ids:[643,4855],
  coverage:[
    [643, 'Pending · hedge leg starts at its pre-fill quote',
      'The pinned caller starts the second opening and closing leg at the quote read before the first leg completes. With a controlled 1-second fill delay, the same original limit no longer crosses the fixture book in either route. The original template, dated BTC/ETH preset, retry behavior and attributable lifecycle remain unverified.'],
    [4855, 'Pending · repricing can change the entry anchor used for risk',
      'The April 2019 author guide defines a retry price adjustment and per-limit-order wait. In two controlled one-step repricing cases, the unchanged caller stores the original limit as the stop anchor and waits through the fill-based stop quote. The original template, dated BTC/ETH preset and attributable lifecycle remain unverified.'],
  ],
  results:[],
  closed_replays:0,
  metrics:null,
  sources:evidenceFiles,
  original_configuration:{market:'Futures_OKCoin_BSV_USD',price_step:0.05,wait_ms:3000,
    calendar_max_wait_order_ms:10000,turtle_max_wait_order_ms:15000},
  author_guide_boundary:'The archived Turtle guide describes price_step as the adjustment unit for incomplete limit orders and max_wait_order as the wait for each limit order. The calendar guide identifies price_step as the limit-order adjustment amount. This bounds the intended settings but does not supply retry sequences, total helper duration, or exact settings for other instruments.',
  fixture_limits:'The program uses the original BSV configuration in a bounded JavaScript context. Quotes, indicators, first-leg helper returns and Turtle fill prices are synthetic. One source step supplies the modeled fill displacement, and an independent 1-second fixture delay separates calendar legs. No venue interaction, real order admission, BTC/ETH replay or settled return is measured.',
  turtle_cases:turtleCases,
  calendar_cases:calendarCases,
  reproduction:'Restore the four .body files using the pinned receipt URLs and source-receipts.json, then run node verify_retry_boundary.cjs <evidence-directory>. It verifies SHA-256 and regenerates this report.',
};
fs.writeFileSync(path.join(scratch,'round128-643-4855-retry-boundary.json'), JSON.stringify(evidenceReport,null,2)+'\n');
console.log('Verified two Turtle repricing cases and four calendar timing cases.');
