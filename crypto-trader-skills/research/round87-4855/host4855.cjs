'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const crypto=require('node:crypto');
const hash=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const pure=fs.readFileSync('official-backtest.js','utf8');
assert.equal(hash(pure),'423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d');
function part(begin,end){const i=pure.indexOf(begin), j=pure.indexOf(end,i+begin.length);assert(i>=0&&j>i);return pure.slice(i,j);}
const helpers=part('var Std={_skip:', 'function init_pako()')+part('function toNonExponential(', 'Module.process=new SandboxProcess')+
    ';var i={};'+part('i._N=function(', ',i._C=function')+';var _N=i._N;';
const payload=fs.readFileSync('mirror-1.md','utf8');
const program=payload.match(/``` javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(hash(program),'0df47dfba0dfa4a120f23e5a76ddf1a2d63d8cd8846e2fca904361264f7bd47f');
const script=new vm.Script(program+'\nmain()',{filename:'unchanged-157372.js'});
const compiled=new vm.Script(helpers,{filename:'official-fmz-numeric-and-indicators.js'});
const inputs=JSON.parse(fs.readFileSync('market-inputs.json','utf8'));
const sentinel=new Error('diagnostic interval finished');
const onlyKnown='Futures_OKCoin_BSV_USD';
const extremaProbe=`[
    TA.Highest([{High:1},{High:5},{High:99}],2,'High'),
    TA.Lowest([{Low:3},{Low:4},{Low:0}],2,'Low'),
    Number.isNaN(_N(NaN,0)),Number.isNaN(_N(0/undefined,0)),_N(3.7,0)
]`;
function testMarket(asset,frames,originalTemplateMissing=false){
    let index=0,lastRound,venueCalls=0,recordCalls=0;
    let params;
    const directions=[];
    const sample={};
    const counts={buy:0,sell:0};
    function current(){return frames[index];}
    const ex={
        GetName(){venueCalls++;return 'Futures_OKCoin';},
        GetCurrency(){return asset+'_USD';},
        GetAccount(){return {Stocks:8};},
        GetTicker(){return {Last:current().bars[50].Close};},
        GetDepth(){const q=current().quote;return {Asks:[{Price:Number(q.ask_price)}],Bids:[{Price:Number(q.bid_price)}]};},
        GetRecords(){recordCalls++;return current().bars;},
        GetPosition(){return [];},
        SetDirection(direction){directions.push(direction);},
    };
    const h={exchange:ex,_C:call=>call(),Log(){},LogProfit(){},LogStatus(){},
        Sleep(ms){assert.equal(ms,3000);if(++index===frames.length) throw sentinel;},
    };
    const ctx=vm.createContext(h,{codeGeneration:{strings:false,wasm:false}});
    compiled.runInContext(ctx,{timeout:600});
    const probe=Array.from(vm.runInContext(extremaProbe,ctx,{timeout:200}));
    assert.deepEqual(probe,[5,3,true,true,3]);
    const realRound=ctx._N;
    ctx._N=(v,d)=>{lastRound=[v,d];return realRound(v,d);};
    if(!originalTemplateMissing) ctx.$={
        set_params(...args){params=JSON.parse(JSON.stringify(args));},
        get_exchange_id(){return `Futures_OKCoin_${asset}_USD`;},
        get_ChinaTimeString(){return 'diagnostic UTC';},
        perform_limited_order(verb,exchange,price,size,close,product,direction){
            assert.equal(exchange,ex);
            assert.equal(close,false);
            assert.equal(verb,'buy');
            assert.equal(product,'futures');
            assert.equal(directions.at(-1),direction);
            assert.equal(lastRound[1],0);
            assert(Number.isNaN(size) && Number.isNaN(lastRound[0]));
            const now=current();
            const atr=ctx.TA.ATR(now.bars,20).at(-1);
            assert(atr>0);
            const high=ctx.TA.Highest(now.bars,20,'High');
            const low=ctx.TA.Lowest(now.bars,20,'Low');
            if(direction==='buy') assert(price<=low); else assert(price>=high);
            ++counts[direction];
            const observation={poll:now.poll,quote:now.quote,atr,high20:high,low20:low,
                               order_side:verb,direction,rounded_size:String(size)};
            if(!sample[direction]) sample[direction]={first:observation};
            sample[direction].last=observation;
            return 0; // Diagnostic intercept before venue submission. No execution.
        },
    };
    let failure=null;
    try{script.runInContext(ctx,{timeout:12000});}catch(e){if(e!==sentinel) failure={name:e.name,message:e.message};}
    if(originalTemplateMissing){
        assert.deepEqual(failure,{name:'ReferenceError',message:'$ is not defined'});
        assert.equal(venueCalls,0);
    }else{
        assert.equal(failure,null);
        assert.equal(index,frames.length);
        assert.equal(recordCalls,frames.length);
        assert.deepEqual(params,[{[onlyKnown]:2},{[onlyKnown]:0},{[onlyKnown]:1},{[onlyKnown]:0.05},3000,15000]);
        assert.equal(counts.buy+counts.sell,directions.length);
    }
    return {probe,failure,context_position_count:ctx.positions_duo.length+ctx.positions_kong.length,
            venueQueries:venueCalls,recordQueries:recordCalls,native_order_requests:0,counts,sample};
}
const result={};
for(const asset of ['BTC','ETH']){
    result[asset]={};
    for(const [name,meta] of Object.entries(inputs[asset].phase_outputs)){
        const file=fs.readFileSync(name);
        const frames=JSON.parse(file.toString('utf8'));
        assert.equal(hash(file),meta.sha256);
        assert.equal(frames.length,meta.polls_after_warmup_and_quote_validation);
        result[asset][name]=testMarket(asset,frames);
        if(!('missing' in result)) result.missing=testMarket(asset,frames.slice(0,1),true);
    }
}
fs.writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n');
