'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const zlib = require('node:zlib');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const path = require('node:path');

const file = name => path.join(__dirname, name);
const digest = buffer => crypto.createHash('sha256').update(buffer).digest('hex');
const input = fs.readFileSync(file('study.json.gz'));
const job = JSON.parse(zlib.gunzipSync(input));
const signedInput = fs.readFileSync(file('prints.json.gz'));
const signedPrints = JSON.parse(zlib.gunzipSync(signedInput));
const output = process.argv[2];
const cutoff = Symbol('study clock finished');

function replay(job) {
  const instruments = ['BTC-USD-260925','BTC-USD-260904'];
  const books = instruments.map(name => job.books[name]);
  const tradeLog = [], marks = [], open = [[],[]], resting = [[],[]];
  const prints = instruments.map(name => signedPrints[name]);
  const printIndex = [0,0];
  const openingBalance = 0.1;
  let fees = 0, realized = 0;
  let i = 0;
  let isFresh = true;
  let depth = [];
  let directions = [];
  let checks = 0;
  let statuses = 0;
  const now = () => job.start + i * 500;
  function useDepth() {
    if (isFresh) {
      depth = books.map(book => book[i].slice(1,3).map(side => side.map(record => [...record])));
      isFresh = false;
    }
  }
  function applyPrints() {
    for (const side of [0,1]) {
      const tape = prints[side];
      while (printIndex[side]<tape.length && tape[printIndex[side]][0]<=now()) {
        const [when,id,price,taker,amount] = tape[printIndex[side]++];
        let available = amount;
        for (const order of resting[side]) {
          if (!order.resting || order.time>=when) continue;
          assert.equal(order.direction,'sell');
          if (taker!=='buy' || price<=Math.round(order.limit*10)) continue;
          const take = Math.min(available,Math.round(order.resting*10));
          if (!take) break;
          const q=take/10, p=order.limit, fee=0.0002*q*100/p;
          fees+=fee;
          order.resting=(Math.round(order.resting*10)-take)/10;
          order.fills.push({q,p,fee,closed:[],witness:{when,id,price:price/10,amount:amount/10,taker}});
          open[side].push({id:order.id,direction:-1,quantity:q,price:p,fee});
          available-=take;
        }
      }
    }
  }
  function mark() {
    let unrealized = 0;
    const midpoints = [];
    for (const side of [0,1]) {
      let [,,] = books[side][i];
      const bids = books[side][i][1], asks = books[side][i][2];
      const px = (bids[0][0]+asks[0][0])/20;
      midpoints.push(px);
      for (const pos of open[side]) {
        unrealized += pos.direction * pos.quantity * 100 * (1/pos.price-1/px);
      }
    }
    marks.push({time:now(),midpoints,realized,fees,unrealized,equity:2*openingBalance+realized-fees+unrealized});
  }
  function makeExchange(side) {
    return {
      SetContractType(type) {
        assert.equal(type, ['quarter','this_week'][side]);
        return instruments[side];
      },
      SetDirection(direction) {
        assert.ok(['buy','sell','closebuy','closesell'].includes(direction));
        directions[side]=direction;
      },
      GetTicker() {
        useDepth();
        let [ts,bids,asks,last] = books[side][i];
        checks++;
        return {Buy:bids[0][0]/10,Sell:asks[0][0]/10,Last:last/10,Time:ts};
      },
      Go(method, limit, qty) {
        useDepth();
        const direction = directions[side];
        const signed = method==='Buy' ? 1 : -1;
        assert.equal(signed, ['buy','closesell'].includes(direction) ? 1 : -1);
        assert.equal(qty,1);
        const closing = direction.startsWith('close');
        const liquidity = depth[side][signed>0 ? 1 : 0];
        const availablePosition = open[side].reduce((acc,pos)=>acc+pos.quantity,0);
        let remaining = closing ? Math.round(Math.min(qty, availablePosition) * 10) : qty * 10;
        const receipt = {id:tradeLog.length+1,time:now(),side,instrument:instruments[side], quote:books[side][i][0], direction,limit,qty, fills:[],rejected:remaining===0};
        for (const level of liquidity) {
          if (!remaining || signed*(level[0]-Math.round(limit*10))>0) break;
          const size = Math.min(remaining,level[1]);
          if (!size) continue;
          const fillQty = size/10, fillPrice=level[0]/10;
          const fee=0.0005 * fillQty * 100 / fillPrice;
          level[1]-=size;
          remaining-=size;
          fees+=fee;
          let closed = [];
          if (!closing) {
            open[side].push({id:receipt.id,direction:signed,quantity:fillQty,price:fillPrice,fee});
          } else {
            let left = fillQty;
            while (left>1e-9) {
              const prior=open[side][0];
              assert.equal(prior.direction,-signed);
              const quantity=Math.min(left,prior.quantity);
              const gain=prior.direction * quantity * 100 * (1/prior.price-1/fillPrice);
              const net=gain - fee*quantity/fillQty - prior.fee*quantity/prior.quantity;
              closed.push({entryId:prior.id,quantity,gain,net});
              realized+=gain;
              prior.fee-=prior.fee*quantity/prior.quantity;
              prior.quantity-=quantity;
              left-=quantity;
              if (prior.quantity<1e-9) open[side].shift();
            }
          }
          receipt.fills.push({q:fillQty,p:fillPrice,fee,closed});
        }
        receipt.resting=remaining/10;
        tradeLog.push(receipt);
        if (receipt.resting) resting[side].push(receipt);
        return {wait:()=>receipt.rejected?null:receipt.id};
      }
    };
  }
  const exchanges = instruments.map((_,side)=>makeExchange(side));
  const scope = {
    ...job.params,exchanges,
    Log(){}, LogStatus(){statuses++;}, _D:()=>String(now()),
    $:{PlotLine(){}},
    Sleep(ms) {
      assert.equal(ms,500);
      mark();
      if (i+1===books[0].length) throw cutoff;
      i++;
      isFresh = true;
      applyPrints();
    }
  };
  try{
    vm.runInNewContext(job.source+'\nmain();', scope, {timeout:60000,filename:'FMZ-1119.js',contextCodeGeneration:{strings:false,wasm:false}});
    assert.fail('original main unexpectedly returned');
  }catch(e){
    if(e!==cutoff)throw e;
  }
  let peak = 2*openingBalance, maxMarkDrawdown=0;
  for (const row of marks) {
    peak=Math.max(peak,row.equity);
    maxMarkDrawdown=Math.max(maxMarkDrawdown,peak-row.equity);
  }
  return {tradeLog,firstMark:marks[0],lastMark:marks.at(-1),open,checks,statuses,maxMarkDrawdown,maxObservedDepthAge:job.counts,mode:'causal displayed L2 at source 500ms polls, plus strictly-through signed trade FIFO for resting sells'};
}

try {
  const result=replay(job);
  result.inputSha256=digest(input);
  result.printInputSha256=digest(signedInput);
  result.sourceSha256=digest(Buffer.from(job.source));
  result.workerSha256=digest(fs.readFileSync(__filename));
  result.marketHashes=job.hashes;
  fs.writeFileSync(file(output),zlib.gzipSync(JSON.stringify(result)));
} catch(err) {
  fs.writeFileSync(file('failure.txt'),String(err.stack||err));
  process.exitCode=1;
}
