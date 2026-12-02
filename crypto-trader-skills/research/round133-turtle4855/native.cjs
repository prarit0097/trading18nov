const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const [root, sourcePath, hostPath] = process.argv.slice(2);
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const markdown = fs.readFileSync(sourcePath);
assert.equal(hash(markdown), '4ab6bfcaef5ef9bae7dbA270d7237d94507e360e759b50505dcafc4fc81ae61a'.toLowerCase());
const source = markdown.toString('utf8').match(/``` javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(hash(source),'0df47dfba0dfa4a120f23e5a76ddf1a2d63d8cd8846e2fca904361264f7bd47f');
const host = fs.readFileSync(hostPath, 'utf8');
assert.equal(hash(host),'423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d');
function extract(from,to) {
  const i=host.indexOf(from), j=host.indexOf(to,i+from.length);
  assert(i>=0 && j>i); return host.slice(i,j);
}
const helpers=extract('var Std={_skip:', 'function init_pako()')+extract('function toNonExponential(', 'Module.process=new SandboxProcess')+
    ';var i={};'+extract('i._N=function(', ',i._C=function')+';var _N=i._N;';
const compiled = new vm.Script(helpers,{filename:'official-fmz-numeric-and-indicators.js'});
const setup=`
const marketKey='Futures_OKCoin_BTC_USD';
Object.assign(price_n,{[marketKey]:1}); Object.assign(num_n,{[marketKey]:1});
Object.assign(minestbuy,{[marketKey]:0.1}); Object.assign(price_step,{[marketKey]:0.1});
Object.assign(contract_min,{[marketKey]:100});
`;
const live = new vm.Script(source+setup+'\nmain();',{filename:'pinned-fmz-4855.js'});
const phaseEnd = Symbol('bounded replay finished');
const tape = JSON.parse(fs.readFileSync(path.join(root,'native-input.json'),'utf8'));

function execute(ticks,bars,positiveControl=null) {
  let i=0, activeDirection, position=null;
  const result={polls:0,record_calls:0,status_updates:0,configured:0,account_calls:0,trade_helper_calls:[],inventory_positive_controls:[],numeric_control:null,first_extrema:null};
  const market={
    GetName:()=> 'Futures_OKCoin', GetCurrency:()=> 'BTC_USD',
    GetAccount(){ result.account_calls++; return {Stocks:1}; },
    GetTicker:()=>({Last:(ticks[i][1]+ticks[i][2])/2}),
    GetDepth:()=>({Bids:[{Price:ticks[i][1]}],Asks:[{Price:ticks[i][2]}]}),
    GetRecords(){ result.record_calls++; assert(bars.length>50); return bars; },
    SetDirection(direction){ assert(positiveControl,'historical branch must not set an order direction'); activeDirection=direction; },
    GetPosition:()=> position===null?[]:[position],
  };
  const helper={
    set_params(price,amount,min,step,wait,timeout){
      assert.equal(price.Futures_OKCoin_BTC_USD,1); assert.equal(amount.Futures_OKCoin_BTC_USD,1);
      assert.equal(min.Futures_OKCoin_BTC_USD,.1); assert.equal(step.Futures_OKCoin_BTC_USD,.1);
      assert.equal(wait,3000); assert.equal(timeout,15000); result.configured++;
    },
    get_exchange_id(ex){ assert.equal(ex,market); return 'Futures_OKCoin_BTC_USD'; },
    get_ChinaTimeString:()=> new Date(ticks[i][0]+8*3600000).toISOString(),
    perform_limited_order(side,ex,quote,quantity,force,kind,direction){
      assert(positiveControl,'historical branch must not invoke missing trade helper');
      assert.equal(kind,'futures'); assert.equal(ex,market); assert.equal(direction,activeDirection);
      assert(Number.isFinite(quantity) && quantity>0); let response=0;
      if (i===0 && direction===positiveControl) {
        assert.equal(force,false); assert.equal(side,'buy');
        position={Type:direction==='buy'?0:1, Amount:quantity, FrozenAmount:0, Price:quote, Profit:0, ContractType:'quarter'};
        response=quantity;
      } else if (i===1 && direction===`close${positiveControl}`) {
        assert(position); assert.equal(force,true); assert.equal(side,'sell'); assert.equal(quantity,position.Amount);
        position=null; response=quantity;
      }
      result.trade_helper_calls.push({poll:i,side,quote,quantity,force,direction,response});
      return response;
    },
  };
  const h={exchange:market,$:helper,_C:f=>f(),Log(){},LogProfit(amount){assert.equal(amount,1);},
    LogStatus(message){ assert(!message.includes('NaN')); result.status_updates++; },
    Sleep(ms){ assert.equal(ms,3000); result.polls++; if(positiveControl) result.inventory_positive_controls.push(position?.Amount??0); if(++i===ticks.length) throw phaseEnd; },
  };
  const ctx=vm.createContext(h,{codeGeneration:{strings:false,wasm:false}});
  compiled.runInContext(ctx,{timeout:600});
  result.numeric_control=Array.from(vm.runInContext("[TA.Highest([{High:1},{High:5},{High:99}],2,'High'),TA.Lowest([{Low:3},{Low:4},{Low:0}],2,'Low'),_N(3.7,0)]",ctx));
  assert.deepEqual(result.numeric_control,[5,3,3]);
  result.first_extrema={highest20:ctx.TA.Highest(bars,20,'High'),lowest20:ctx.TA.Lowest(bars,20,'Low'),atr20:ctx.TA.ATR(bars,20).at(-1)};
  assert(result.first_extrema.atr20>0);
  try { live.runInContext(ctx,{timeout:18000}); assert.fail('expected bounded end'); }
  catch (e) { if(e!==phaseEnd) throw e; }
  assert.equal(result.record_calls,ticks.length); assert.equal(result.status_updates,ticks.length); assert.equal(result.polls,ticks.length); assert.equal(result.configured,1);
  assert.equal(result.account_calls,ticks.length); assert.equal(position,null);
  result.ending_local_positions=ctx.positions_duo.length+ctx.positions_kong.length;
  assert.equal(result.ending_local_positions,0);
  return result;
}
const historical=execute(tape.polls,tape.bars);
assert.equal(historical.trade_helper_calls.length,0);
assert.equal(historical.first_extrema.lowest20,62256);
assert.equal(historical.first_extrema.highest20,67394.4);
const clock=tape.polls[0][0];
const controlLong=execute([[clock,62255,62255.1],[clock+3000,51000,51000.1]], tape.bars,'buy');
const controlShort=execute([[clock,67395,67395.1],[clock+3000,78000,78000.1]], tape.bars,'sell');
for (const [direction,res] of [['buy',controlLong],['sell',controlShort]]) {
  assert.deepEqual(res.trade_helper_calls.filter(x=>x.response>0).map(x=>x.direction),[direction,`close${direction}`]);
  assert(res.inventory_positive_controls[0]>0); assert.equal(res.inventory_positive_controls[1],0);
}
const report={markdown_sha256:hash(markdown),source_sha256:hash(source),fmz_pure_ta_bundle_sha256:hash(host),historical,controls:{long:controlLong,short:controlShort},scope:'Original program executes with configured BTC map, pinned FMZ numeric and TA functions, flat one BTC fixture and no physical trading. Only separate synthetic controls return mock downstream fill quantities.'};
fs.writeFileSync(path.join(root,'native-proof.json'),JSON.stringify(report,null,2)+'\n'); console.log(JSON.stringify(report));
