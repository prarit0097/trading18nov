const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {createHash} = require('node:crypto');
const hostProcess = require('node:process');
const read = file => fs.readFileSync(path.join(__dirname, file));
const dig = value => createHash('sha256').update(value).digest('hex');
const job = JSON.parse(read('job1101.json'));
assert.equal(dig(job.script), job.script_sha256);
const archive = JSON.parse(read('2020-02-03-Futures_Bybit-BTC_USD.swap.json'));
const start = Date.parse('2020-02-03T11:27:00Z');
const end = Date.parse('2020-02-03T11:43:00Z');
const scale = 10 ** archive.detail.quotePrecision;
const sourceBars = archive.data.filter(row => start - 20 * 60000 <= row[0] && row[0] <= end)
  .map(([Time, Open, High, Low, Close]) => ({Time, Open: Open / scale, High: High / scale, Low: Low / scale, Close: Close / scale}));
assert.equal(sourceBars.length, 37);

const cut = Symbol('end of diagnostic');
const toJSON = value => JSON.parse(JSON.stringify(value));
const MA = (bars, period) => bars.map((_, index) => index + 1 < period ? null :
  bars.slice(index + 1 - period, index + 1).reduce((sum, bar) => sum + bar.Close, 0) / period);

function run(isVirtual) {
  let time = start;
  let amount = 0;
  let side = null;
  const actions = [];
  const chart = [];
  const warnings = [];
  const snapshots = [];
  const boundary = [];
  function hypotheticalPositionUpdate(type, price, lots) {
    assert.equal(price, -1);
    assert.ok(lots >= 0);
    assert.ok((type === 'Buy' && side === 'buy') || (type === 'Sell' && side === 'closebuy'));
    actions.push({time,type,side,price,lots});
    amount += type === 'Buy' ? lots : -lots;
    assert.ok(amount >= 0);
    return actions.length;
  }
  function DateAtClock(...args) {
    return args.length ? new Date(...args) : new Date(time);
  }
  const exchange = {
    GetName: () => 'Futures_Bybit',
    IO: (...args) => boundary.push(['offline-only connector selection', ...args]),
    SetTimeout: value => boundary.push(['timeout',value]),
    SetContractType: value => boundary.push(['contract',value]),
    SetMarginLevel: value => boundary.push(['margin',value]),
    GetPosition: () => amount ? [{Type:0,Amount:amount}] : [],
    GetRecords: () => sourceBars.filter(bar => bar.Time <= time).map(bar => {
      if (bar.Time + 60000 <= time) return {...bar};
      return {...bar,High:bar.Open,Low:bar.Open,Close:bar.Open};
    }),
    SetDirection: value => { side = value; },
    Buy: (...args) => hypotheticalPositionUpdate('Buy',...args),
    Sell: (...args) => hypotheticalPositionUpdate('Sell',...args),
    GetOrders: () => { boundary.push(['read orders',time]); return []; },
    CancelOrder: () => { throw Error('Known clean state has no working orders'); },
  };
  const options = Object.fromEntries(Object.entries(job.confirmed_param_values).filter(([key]) => !key.startsWith('$$$__cmd__$$$')));
  options.direction = 0;
  const scope = vm.createContext({...options, exchanges:[exchange], IsVirtual:() => isVirtual,
    _C:fn=>fn(), _CDelay:()=>null, _N:value=>Number(value), _D:()=>new Date(time).toISOString(),
    Version:()=> 'isolated-recorded-decision-control', Date:DateAtClock,
    TA:{MA},
    $:{PlotRecords:()=>null,PlotLine:()=>null,PlotFlag:(...args)=>chart.push([...args])},
    Log:(value)=>{if (String(value).startsWith('出错了')) warnings.push(String(value));},
    LogStatus:value=>{const match=value.match(/`(.*?)`/s); if(match){const row=JSON.parse(match[1]).rows[0]; if(snapshots.at(-1)?.bar!==row[0]) snapshots.push({time,bar:row[0],holdAmount:row[1],lastClose:row[4]});}},
    GetCommand:()=> { boundary.push(['scripted stop command',time]); return '停止'; },
    Sleep:ms=>{if (time+ms>=end) throw cut; time+=ms;},
  },{codeGeneration:{strings:false,wasm:false}});
  vm.runInContext(job.script,scope,{timeout:1500,filename:'archived_1101.js'});
  let termination='return';
  try { vm.runInContext('main()',scope,{timeout:1500}); }
  catch (error) { if (error!==cut) throw error; termination='diagnostic cutoff'; }
  const final=toJSON(vm.runInContext('({barCnt,startTime,holdAmount,localIsShock})',scope));
  assert.equal(final.startTime,null);
  assert.equal(warnings.length,0);
  return {isVirtual,termination,final,actions,chart,boundary,snapshots};
}
const virtual=run(true);
const nonvirtualControl=run(false);
assert.equal(virtual.final.barCnt,15);
assert.equal(nonvirtualControl.final.barCnt,13);
assert.ok(!virtual.chart.some(row=>row[2]==='EXT'));
assert.ok(nonvirtualControl.chart.some(row=>row[2]==='EXT'));
assert.ok(virtual.actions.length>0 && nonvirtualControl.actions.length>0);
const out={market:'Bybit BTCUSD inverse perpetual minute candles, Bybit-sourced FMZ archive',mode:'isolated unchanged authored JS, recorded market bars with hypothetical fills solely to test decision and lifecycle branches',script_sha256:job.script_sha256,worker_sha256:dig(read('decision1101.cjs')),market_sha256:dig(read('2020-02-03-Futures_Bybit-BTC_USD.swap.json')),start,end,virtual,nonvirtualControl};
fs.writeFileSync(path.join(__dirname,'control-'+hostProcess.argv[2]+'.json'),JSON.stringify(out,null,2)+'\n');
