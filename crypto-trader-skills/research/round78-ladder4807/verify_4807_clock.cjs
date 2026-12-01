const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const target = process.argv[2] || '.';
const doc = fs.readFileSync(path.join(target, '4807.md'));
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(doc), 'ad0bc27bd7f17da91b102207736ded174081ddccd08b749997f70094242df436');
const body = doc.toString('utf8').match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(hash(body), '49011090fefe430b2c37c522b7637b4af8849c1d482a6e6f864a5342f8607434');
const params = {jizhun:1,fanwei:5,maxliang:0.5,xianbijia:6000,lirun:1,zhanghushu:12};
const program = new vm.Script(body + '\nmain();', {filename:'pinned-fmz-4807.js'});
const venue = ['Huobi','OKCoin'];

function runControl({cycles, changedSizeAt = 0, offsetMs = 0, failDepthAt = 0}) {
  const termination = Symbol('bounded end');
  const events = [];
  let clock = 0;
  let poll = 0;
  let bookTimestampReads = 0;
  const unusedAcks = [];
  const recipeQuote = [[6030,6031],[6000,6001]];
  const account = {Balance:15000,Stocks:2,FrozenBalance:0,FrozenStocks:0};
  function book(v) {
    const [bid,ask] = recipeQuote[v];
    const quantity = changedSizeAt > 0 && poll >= changedSizeAt ? 1.01 : 1;
    return {Bids:[{Price:bid,Amount:quantity}],Asks:[{Price:ask,Amount:1}],get Time(){bookTimestampReads++; return 1485457200000 + offsetMs * v;}};
  }
  function event(name, slot, ...details) {events.push({poll,clock,name,venue:venue[slot],details});}
  function market(slot) {
    function immediate(method, price, amount) {
      event(method, slot, price, amount, 'direct');
      clock += 170;
      event(method+'Return', slot, false);
      return false;
    }
    return {
      GetName:()=>venue[slot],
      GetDepth(){event('initial depth',slot); return book(slot);},
      GetOrders(){event('open orders',slot); clock+=65; return [];},
      Buy:(price, amount)=>immediate('Buy',price,amount),
      Sell:(price, amount)=>immediate('Sell',price,amount),
      Go(method,...args) {
        if (method === 'GetAccount' && slot === 0) {
          if (poll === cycles) throw termination;
          poll += 1;
        }
        if (method === 'Buy' || method === 'Sell') {
          event(method,slot,...args,'Go');
          return {wait(){unusedAcks.push(method); throw new Error('Unexpected order acknowledgement wait');}};
        }
        assert.ok(method === 'GetAccount' || method === 'GetDepth');
        event(method+'Go',slot);
        const available = clock + (method === 'GetAccount' ? [30,80][slot] : [10,120][slot]);
        return {wait() {
          clock = Math.max(clock, available);
          event(method+'WaitReturn',slot);
          if (method === 'GetAccount') return account;
          return poll === failDepthAt && slot === 1 ? null : book(slot);
        }};
      },
    };
  }
  try {
    program.runInNewContext({...params,exchanges:[market(0),market(1)],Date:class extends Date {constructor(){super(1485457200000+clock);}},Log(){},Sleep(ms){event('Sleep',2,ms);clock+=ms;},_N:(x,d)=>Math.trunc((x+1e-10)*10**d)/10**d}, {timeout:1000,contextCodeGeneration:{strings:false,wasm:false}});
    assert.fail('Authored loop returned unexpectedly');
  } catch (error) {if(error !== termination) throw error;}
  return {events,bookTimestampReads,order_ack_waits:unusedAcks.length};
}
const first = runControl({cycles:2,offsetMs:86400000});
const orderNames = ['Buy','Sell'];
const orderEvents = first.events.filter(event=>orderNames.includes(event.name));
assert.deepEqual(orderEvents.filter(event=>event.poll===1).map(event=>[event.name,event.venue,event.clock,event.details[2]]),[['Sell','Huobi',265,'Go'],['Buy','OKCoin',265,'direct']]);
assert.deepEqual(first.events.find(event=>event.name==='Sleep').details,[210]);
assert.equal(first.events.find(event=>event.poll===2).clock,645);
assert.equal(first.bookTimestampReads,0);
assert.equal(first.order_ack_waits,0);
assert.equal(first.events.filter(event=>event.name==='BuyReturn').length,2);

const stale = runControl({cycles:22,changedSizeAt:22,offsetMs:86400000});
const countOrders = poll=>stale.events.filter(event=>event.poll===poll && orderNames.includes(event.name)).length;
assert.equal(countOrders(20),2);
assert.equal(countOrders(21),0);
assert.equal(countOrders(22),2);
assert.equal(stale.events.some(event=>event.poll===21 && event.name==='Sleep'),false);
assert.equal(stale.bookTimestampReads,0);
const missingLeg = runControl({cycles:2,failDepthAt:1});
assert.equal(missingLeg.events.some(event=>event.poll===1 && orderNames.includes(event.name)),false);
assert.equal(missingLeg.events.some(event=>event.poll===1 && event.name==='Sleep'),false);
assert.equal(missingLeg.events.find(event=>event.poll===2).clock,265);

const result = {pinned_document_sha256:hash(doc),source_sha256:hash(body),params,controlled_meaning:'Synthetic request duration and rejection controls. No order was transmitted and no fill or historical performance was estimated.',normal_two_poll_trace:first,deeply_stale_trace:{bookTimestampReads:stale.bookTimestampReads,order_ack_waits:stale.order_ack_waits,late_events:stale.events.filter(event=>event.poll>=20)},missing_market_response_trace:missingLeg};
fs.writeFileSync(path.join(target,'clock4807.json'),JSON.stringify(result,null,2)+'\n');
console.log('Verified untouched source two-venue sequencing, missing depth path, unused order result and age/dedup behavior');
