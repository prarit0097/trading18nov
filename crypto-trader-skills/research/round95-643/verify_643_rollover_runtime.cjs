const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');

const root = __dirname;
const file = name => path.join(root, name);
const load = name => JSON.parse(fs.readFileSync(file(name), 'utf8'));
const sha = payload => crypto.createHash('sha256').update(payload).digest('hex');
const raw = fs.readFileSync(file('643.md'));
assert.equal(sha(raw), '125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47');
const js = raw.toString('utf8').match(/\x60{3}\s*javascript\r?\n([\s\S]+?)\r?\n\x60{3}/)[1];
assert.equal(sha(js), 'e4558b8f326c331b7413056c911b5155c090d6479ee970df39a171d2abd3e119');
const witness = new vm.Script(js+'\nmain()', {filename: 'original-643.js'});
const periods = load('rollover-market.json');
const framesRaw = fs.readFileSync(file('rollover-frames.json'));
assert.equal(sha(framesRaw), periods.data_shape.frames_sha256);
const marketFrames = JSON.parse(framesRaw);
const stop = Symbol('diagnostic stopped after declared frames');

function run({frames, injectNewHistory}) {
  let poll = 0;
  let role = null;
  let direction = null;
  let accountReads = 0;
  let orderBookReads = 0;
  let mins = 1000;
  let maxs = 0;
  let positionReads = 0;
  let maCalls = 0;
  let newHistorySkips = 0;
  let liveRisk = 0;
  let qty = 100;
  const records = {this_week:0,next_week:0,quarter:0};
  const calls = [];
  const account = {Stocks:10,Info:{info:{bsv:{account_rights:10,keep_deposit:1,profit_real:0,profit_unreal:0,risk_rate:11}}}};

  const env = {
    PD_LONG:0, PD_SHORT:1, PERIOD_H1:3600,
    _C(method,...args){return method(...args);},
    Log(msg){if(String(msg).includes('nw_records.length'))newHistorySkips++;},
    LogStatus(){},
    LogProfit(){liveRisk++;},
    Sleep(ms){assert.equal(ms,3000);poll++;if(poll >= frames.length)throw stop;},
    TA:{MA(data,p){assert.equal(p,30);maCalls++;return [data[0].Close];}},
    $:{
      set_params(precision,quant,min,steps,delay,maxWait){
        assert.equal(precision.Futures_OKCoin_BSV_USD,2);
        assert.equal(quant.Futures_OKCoin_BSV_USD,0);
        assert.equal(min.Futures_OKCoin_BSV_USD,1);
        assert.equal(steps.Futures_OKCoin_BSV_USD,0.05);
        assert.equal(delay,3000);
        assert.equal(maxWait,10000);
      },
      retry_get_account(){accountReads++;return account;},
      get_exchange_id(){return 'Futures_OKCoin_BSV_USD';},
      get_ChinaTimeString(){return 'local fixture';},
      perform_limited_order(action,ex,price,sizing,flag,kind,orderDirection){
        assert.equal(direction,orderDirection);
        assert.equal(ex,env.exchange);
        const mayReturn = (role === 'this_week' && direction === 'closebuy') ? Math.min(qty,sizing) : 0;
        qty -= mayReturn;
        calls.push({role,action,direction,price,quantity:sizing,fixture_return:mayReturn,flag,kind});
        return mayReturn;
      },
    },
    exchange:{
      SetMarginLevel(level){assert.equal(level,10);},
      GetName(){return 'Futures_OKCoin';},
      GetCurrency(){return 'BSV_USD';},
      GetOrders(){return [];},
      SetContractType(next){assert.ok(['this_week','next_week','quarter'].includes(next));role=next;},
      GetDepth(){
        const {bid,ask,bidSize,askSize,receive_us}=frames[poll][role];
        assert.ok(receive_us<=frames[poll].utc_us);
        orderBookReads++;
        return {Bids:[{Price:bid,Amount:bidSize}],Asks:[{Price:ask,Amount:askSize}]};
      },
      GetRecords(period){
        assert.equal(period,3600);
        records[role]++;
        const count = role==='next_week'&&!injectNewHistory ? frames[poll].new_next_week_H1_count_including_forming : 51;
        const price=(frames[poll][role].bid+frames[poll][role].ask)/2;
        if(role==='next_week'){mins=Math.min(mins,count);maxs=Math.max(maxs,count);}
        return Array.from({length:count},()=>({Close:price}));
      },
      GetPosition(){
        positionReads++;
        return qty===0?[]:[{ContractType:'this_week',Type:0,Amount:qty,Price:frames[poll].this_week.bid}];
      },
      SetDirection(value){direction=value;},
    },
  };

  try {witness.runInNewContext(env,{timeout:20000,contextCodeGeneration:{strings:false,wasm:false}});}
  catch(error){if(error!==stop)throw error;}
  return {polls:poll,accountReads,orderBookReads,records,positionReads,maCalls,nextWeekH1Range:[mins,maxs],
          newHistorySkips,simulatedHelperOrderCalls:calls,fixture_unmatched_end:qty,periodicEquityReports:liveRisk};
}
const actual = run({frames: marketFrames, injectNewHistory:false});
assert.equal(actual.polls,18799);
assert.deepEqual(actual.records,{this_week:18799,next_week:18799,quarter:0});
assert.deepEqual(actual.nextWeekH1Range,[1,16]);
assert.equal(actual.newHistorySkips,actual.polls);
assert.deepEqual(actual.simulatedHelperOrderCalls,[]);
assert.equal(actual.positionReads,0);
assert.equal(actual.fixture_unmatched_end,100);
assert.equal(actual.periodicEquityReports,0);
const positive = run({frames: marketFrames.slice(0,1), injectNewHistory:true});
assert.equal(positive.positionReads,1);
assert.equal(positive.maCalls,3);
assert.equal(positive.fixture_unmatched_end,0);
assert.deepEqual(positive.simulatedHelperOrderCalls.map(e=>[e.role,e.direction,e.quantity]),[
  ['quarter','closebuy',0],['next_week','closebuy',0],['this_week','closebuy',100],
]);
const probes = load('template-endpoint-receipts.json').map(row=>{
  if(!row.file)return row;
  const data=fs.readFileSync(file(row.file));
  return {...row,sha256:sha(data),zip_magic:data.subarray(0,4).toString('hex')==='504b0304',
          record_count:row.source.startsWith('wayback')&&row.status===200 ? JSON.parse(data).length : null};
});
assert.ok(probes.every(x=>x.zip_magic!==true));
const result = {
  strategy_id:643, publisher_id:157635, source_md_sha256:sha(raw), source_javascript_sha256:sha(js),
  coverage:[[643,'Pending · on expiry original H1 gate blocks imbalance handling',
    'At the November 1, 2019 weekly rollover the newly listed next-week contract has at most 16 H1 candles. In 18,799 market-driven BSV polls, the unchanged source skips the account position and all close calls. Original helper, BTC/ETH settings and attributed settled fills remain unverified.']],
  results:[],
  market_evidence:periods,
  unchanged_BSV_replay:{assumptions:[
    'Venue-mapped post-roll this_week=BSV-USD-191108, next_week=BSV-USD-191115, quarter=BSV-USD-191227, using report timestamps received by the cutoff.',
    'Source pinned for authored BSV. Only its initial dependency calls are permitted with inert local contract metadata and synthetic account input. These do not model the missing original template executions.',
    'Existing current week is generously given 51 mock H1 records so the isolatable freshly issued next-week readiness check is reached. The stop occurs before any MA or order branch. Its 1–16 H1 counts derive from all nonempty trade hours on the actual new instrument.',
    'A 100-lot unmatched long is a test account fixture after the earlier weekly leg expires. No assertion about any trader position or settled loss. This evidence does not assume where or how the expired leg would be priced.',
    'Positive control overrides the unavailable history with a synthetic 51-row count and midpoint MA levels solely to verify the same source can reach its repair branch. Its simulated helper returns do not represent executions.'
  ], actual, positive_control:positive},
  template_recovery_public_checks:probes,
  limitations:[
    'Historical expiry rules and recorded first/last activity bind the role handover and H1 bar horizon. The exact FMZ alias transition, host backfill policy, venue settlement mark and original template package are still unverified.',
    'Earliest lawful 51st distinct H1 bucket is a lower bound for the successor instrument if the host does not carry earlier contracts. Adequate archival bars after November 1, actual data gaps and outage delays may move admission later.',
    'No live order or private account API participated in these checks. No BTC, ETH or BSV closed performance is recorded.'
  ],
  source_links:[
    'https://www.fmz.com/strategy/157635',
    'https://www.pcclean.io/45gd',
    'https://www.okx.com/en-us/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time',
    'https://docs.tardis.dev/historical-data-details/okex-futures',
    'https://api.tardis.dev/v1/exchanges/okex-futures'
  ]
};
const target=file('fmz-native-round95-643-expiry-warmup.json');
fs.writeFileSync(target,JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({polls:actual.polls,range:actual.nextWeekH1Range,unmatched:actual.fixture_unmatched_end,
  heldRepairedAfterMockWarmup:positive.fixture_unmatched_end,report_sha256:sha(fs.readFileSync(target))}));
