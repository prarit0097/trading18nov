'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const sha = data => crypto.createHash('sha256').update(data).digest('hex');

const pure = fs.readFileSync('official-backtest.js', 'utf8');
assert.equal(sha(pure), '423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d');
function extract(start, end) {
    const from = pure.indexOf(start);
    const to = pure.indexOf(end, from + start.length);
    assert(from >= 0 && to > from);
    return pure.slice(from, to);
}
const helpers = extract('var Std={_skip:', 'function init_pako()') +
    extract('function toNonExponential(', 'Module.process=new SandboxProcess') +
    ';var i={};' + extract('i._N=function(', ',i._C=function') + ';var _N=i._N;';
const raw = fs.readFileSync('mirror-1.md','utf8');
const source = raw.match(/``` javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(sha(source),'0df47dfba0dfa4a120f23e5a76ddf1a2d63d8cd8846e2fca904361264f7bd47f');
const program = new vm.Script(source + '\nmain()', {filename:'unchanged-157372.js'});
const official = new vm.Script(helpers, {filename:'official-fmz-numeric-and-indicators.js'});
const sentinel = new Error('end of modeled polls');

const records = Array.from({length:60}, (_,i) => ({
    Time:i*60000,Open:100, High:i===47?103:101, Low:i===47?97:99, Close:100, Volume:1,
}));
const open = {long:[97.0,96.95],short:[103.05,103.0]};
const exit = {
    long:{stop:[91.0,90.95],target:[104.05,104.0],channel:[101.05,101.0]},
    short:{stop:[109.05,109.0],target:[96.0,95.95],channel:[99.0,98.95]},
};

function measure(side, route, closed) {
    let poll=0, currentDirection, venue=0, ctx;
    const snapshots=[], calls=[];
    const openDirection=side==='long'?'buy':'sell';
    const closeDirection=side==='long'?'closebuy':'closesell';
    const quotes=[open[side],exit[side][route],open[side]];
    const exchange={
        GetName(){return 'Futures_OKCoin';},
        GetCurrency(){return 'BSV_USD';},
        GetAccount(){return {Stocks:8};},
        GetTicker(){return {Last:100};},
        GetDepth(){const [ask,bid]=quotes[poll];return {Asks:[{Price:ask}],Bids:[{Price:bid}]};},
        GetRecords(){return records;},
        GetPosition(){return venue?[{Amount:venue,FrozenAmount:0,Price:100,Profit:0,Type:side==='long'?0:1,ContractType:'diagnostic'}]:[];},
        SetDirection(value){currentDirection=value;},
    };
    const host={
        exchange,
        _C:call=>call(),
        Log(){},
        LogStatus(){},
        LogProfit(){},
        Sleep(ms){
            assert.equal(ms,3000);
            snapshots.push({poll,venue, tracked_long:ctx.positions_duo.length,tracked_short:ctx.positions_kong.length});
            if(++poll===quotes.length) throw sentinel;
        },
        $:{
            set_params(...args){
                assert.equal(JSON.stringify(args),JSON.stringify([{Futures_OKCoin_BSV_USD:2},{Futures_OKCoin_BSV_USD:0},{Futures_OKCoin_BSV_USD:1},{Futures_OKCoin_BSV_USD:0.05},3000,15000]));
            },
            get_ChinaTimeString(){return 'modeled clock';},
            get_exchange_id(ex){assert.equal(ex,exchange);return 'Futures_OKCoin_BSV_USD';},
            perform_limited_order(verb,ex,price,requested,force,kind,direction){
                assert.equal(ex,exchange);
                assert.equal(kind,'futures');
                assert.equal(direction,currentDirection);
                let returned=0;
                if(!force && direction===openDirection && poll!==1) {
                    assert.equal(verb,'buy');
                    returned=4;
                    venue+=returned;
                }
                if(force) {
                    assert.equal(verb,'sell');
                    assert.equal(direction,closeDirection);
                    assert.equal(poll,1);
                    assert.equal(requested,4);
                    returned=closed;
                    venue-=returned;
                }
                calls.push({poll,verb,price,requested,force,direction,returned,caller:new Error().stack.split('\n')[2].trim()});
                return returned;
            },
        },
    };
    ctx=vm.createContext(host,{codeGeneration:{strings:false,wasm:false}});
    official.runInContext(ctx,{timeout:1500});
    const ta = Array.from(vm.runInContext(
        "[TA.ATR(exchange.GetRecords(),20).at(-1),TA.Highest(exchange.GetRecords(),20,'High'),TA.Lowest(exchange.GetRecords(),20,'Low'),TA.Highest(exchange.GetRecords(),10,'High'),TA.Lowest(exchange.GetRecords(),10,'Low')]",
        ctx,{timeout:500}));
    assert.deepEqual(ta.slice(1),[103,97,101,99]);
    assert(ta[0]>2&&ta[0]<3);
    try{program.runInContext(ctx,{timeout:1000});}catch(e){if(e!==sentinel) throw e;}
    assert.equal(snapshots.length,3);
    const closing=calls.filter(x=>x.force);
    assert.equal(closing.length,1, JSON.stringify({side,route,closed,ta,calls}));
    assert.equal(snapshots[0].venue,4);
    assert.equal(snapshots[1].venue,4-closed);
    assert.equal(snapshots[1].tracked_long+snapshots[1].tracked_short,0);
    assert.equal(snapshots[2].venue,8-closed);
    assert.equal(snapshots[2].tracked_long+snapshots[2].tracked_short,1);
    return {side,route,closed,indicator_values:ta,quotes,snapshots,calls};
}
try{
const cases=[];
for(const side of ['long','short']){
    for(const route of ['stop','target','channel']){
        for(const closed of [0,2,4]) cases.push(measure(side,route,closed));
    }
}
assert.equal(new Set(cases.map(x=>x.calls.find(c=>c.force).caller)).size,6);
fs.writeFileSync('close-contract4855.json',JSON.stringify({
    status:'pending_no_score',
    source:'https://www.fmz.com/strategy/157372',
    pinned_source_sha256:sha(source),
    pinned_runtime_sha256:sha(pure),
    scope:'Exact caller, official indicator/numeric helper, authored BSV-only sizing key, synthetic bar/quote transitions and separately mocked missing order helper. No market fill, Bitcoin or Ethereum result, account use or trading activity.',
    independently_varied_contract:'Four modeled opening fills, closing helper modeled to fill zero, two or four at each of the six source exits. A short entry requests the same action verb buy with SetDirection sell, so the withdrawn helper defines real buy/sell routing.',
    case_count:cases.length, stranded_cases:cases.filter(x=>x.snapshots[1].venue>0).length,
    source_result:'Close results are discarded for every tested exit. An existing exchange position is read for display, and local arrays are only reset when the exchange response is empty. Remaining qty never repopulates local stops. The next matching signal can add four more untracked or partially tracked contracts.',
    absent_observations:['Original template return/fill guarantees for force=true','Deployment BTC/ETH sizing/market/bar period settings','Historical admitted open and final close with verifiable net fees'],
    metrics:{closed_trades:null,win_rate:null,gross_pnl:null,net_pnl:null,drawdown:null},cases,
},null,2)+'\n');
}catch(e){fs.writeFileSync('diagnostic-error.txt',e.stack);process.exitCode=1;}


