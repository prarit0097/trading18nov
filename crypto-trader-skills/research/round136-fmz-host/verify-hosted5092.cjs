const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const path = require('node:path');
const [enginePath, docPath, marketPath, minutesText = '1'] = process.argv.slice(2);
const minutes = Number(minutesText);
assert([1, 12].includes(minutes));
const digest = data => crypto.createHash('sha256').update(data).digest('hex');
const tape = fs.readFileSync(marketPath);
const expectedHash = minutes === 1
  ? '3d3338ac15ba3b3647265fe5b91341ddd7b79f3805da547b9eca1a7ad2e20b24'
  : '0f04e95c2eec7dec1f33943e5bfd20803f65c852c607af36befde59a2e883f9f';
assert.equal(digest(tape), expectedHash);
const sourceFile = fs.readFileSync(docPath);
assert.equal(digest(sourceFile), 'a1797fda315a7468d1f665412e8eefe2d90242bb678e954265f58bfeabc83df8');
const source = sourceFile.toString('utf8').match(/[`]{3}\s*javascript\r?\n([\s\S]+?)\r?\n[`]{3}/)[1].trim();
assert.equal(digest(source), 'e9ecc4457e5e537a34d4f73c9b05f9a01f0a1edf5778898bc8ecbc1a1ce3d848');
const engine = require(enginePath);
const firstBook = JSON.parse(tape).data.find(row => row[1].length === 3 && row[2].length === 3);
const cash = (firstBook[1][0][0] + firstBook[2][0][0]) / 20;
const start = Date.parse('2026-12-01T00:00:00Z');
const end = start + minutes * 60000;
const queries = [];
global.__offlineProbe = text => {
  const url = new URL(text);
  assert.equal(url.origin + url.pathname, 'https://q.fmz.com/data/history');
  assert.equal(url.searchParams.get('eid'), 'OKX');
  assert.equal(url.searchParams.get('symbol'), 'BTC_USDT');
  assert.equal(+url.searchParams.get('to') * 1000, end);
  queries.push(text);
  return tape.toString('utf8');
};
setTimeout(() => {
  const ctx = engine.VCtx({
    start:'2026-12-01 00:00:00',end:`2026-12-01 00:${String(minutes).padStart(2,'0')}:00`,period:'1m',basePeriod:'1m',
    exchanges:[{eid:'OKX',currency:'BTC_USDT',balance:cash,stocks:1}],
  });
  const native = ctx.scope;
  const exchange = {...native.exchange};
  const now = () => new native.Date().getTime();
  const finished = Symbol('next full poll does not fit in tape');
  const polls = [], orderCalls = [], sleeps = [], marks = [];
  let current;
  exchange.GetTrades = () => {
    if (now() >= end) throw finished;
    current = {trade_before:now()};
    const trades = native.exchange.GetTrades();
    Object.assign(current, {trade_after:now(),count:trades.length,first:trades[0],last:trades.at(-1),trades});
    assert(trades.every(trade => trade.Time <= now()));
    polls.push(current);
    return trades;
  };
  exchange.GetDepth = () => {
    current.depth_before = now();
    const book = native.exchange.GetDepth();
    Object.assign(current,{depth_after:now(),book});
    return book;
  };
  exchange.GetAccount = () => {
    const account = native.exchange.GetAccount();
    if (current) current.account = account;
    return account;
  };
  for (const key of ['Buy','Sell','CancelOrder','GetOrder']) {
    exchange[key] = (...args) => {
      orderCalls.push({key,clock:now(),args});
      return native.exchange[key](...args);
    };
  }
  const underscore = typeof engine.reduce === 'function' ? engine : global._;
  assert.equal(typeof underscore?.reduce, 'function');
  try {
    new vm.Script(source+'\nmain()').runInNewContext({
      ...native, _:underscore, exchange,
      BurstThresholdPct:0.00005,BurstThresholdVol:10,MinStock:0.1,
      CalcNetInterval:60,BalanceTimeout:10000,TickInterval:280,
      Sleep(ms) {
        const before = now();
        if (before + ms >= end) {
          sleeps.push([ms,before,end,true]);
          throw finished;
        }
        const result = native.Sleep(ms);
        sleeps.push([ms,before,now(),false]);
        return result;
      },
      LogProfit(value) {
        marks.push([now(),value]);
        return native.LogProfit(value);
      },
    },{timeout:6000,contextCodeGeneration:{strings:false,wasm:false}});
    assert.fail('Source should reach the tape boundary');
  } catch (error) {
    if (error !== finished) throw error;
  }
  const terminalClock = now();
  const finalAccount = polls.at(-1)?.account;
  const result = JSON.parse(ctx.Join());
  const proof = {
    mode:'Official FMZ local engine consuming a fixed FMZ real-tick history response through its bounded offline market callback',
    engine_sha256:digest(fs.readFileSync(enginePath)),source_sha256:digest(source),market_sha256:digest(tape),
    initial_funded_btc:1,initial_funded_usdt:cash,first_book_clock:firstBook[0],requested_window:[start,end],
    queries,terminalClock,polls,orderCalls,sleeps,marks,finalAccount,
    hostFinished:result.Finished,hostStatus:result.BacktestStatus,hostExecutions:result.Orders,hostSnapshots:result.Snapshots,
  };
  const summary = {counts:polls.map(p=>p.count),polls:polls.length,completePolls:sleeps.filter(x=>x[0]===280&&!x[3]).length,
    books:polls.map(x=>[x.book?.Bids?.length,x.book?.Asks?.length]),orderCalls,marks,terminalClock,finalAccount,
    hostFinished:result.Finished, hostStatus:result.BacktestStatus, hostExecutions:result.Orders};
  const proofPath = path.join(path.dirname(marketPath),`official-fmz-tick-run-${minutes}m.json`);
  fs.writeFileSync(proofPath,JSON.stringify(proof,null,2)+'\n');
  console.log(JSON.stringify(summary));
},700);


