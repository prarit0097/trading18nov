const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');
const target = process.argv[2] || '.';
const original = fs.readFileSync(path.join(target,'39.md'));
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
assert.equal(sha(original),'256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f');
const source=original.toString('utf8').match(/```\s*javascript\r?\n([\s\S]+?)\r?\n```/)[1];
assert.equal(sha(source),'4c2936af9f24c6ab6402eefb7bc1bbf15707cbc1fb142fd460646c1e0c521da9');
const program=new vm.Script(source+'\nmain();',{filename:'pinned-fmz-39.js'});
const end=Symbol('bounded stop');
const q=(Buy,Sell)=>({Buy,Sell,Last:(Buy+Sell)/2});
const trigger=[q(0.052,0.0521),q(2000,2002),q(40000,40010)];
const reverseTrigger=[q(0.0488,0.0489),q(2000,2002),q(40000,40010)];
const highSpend=[q(0.17,0.171),q(6000,6001),q(40000,40010)];
const near = (a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} vs ${b}`);

function exercise({scenario,tickers=trigger,thirdFails=false,applyOnDispatch=false,fee=0,quoteB='USDT',quoteC='USDT',sharedStart=1000,reverse=false}) {
    const wallets={A:{BTC:0.5,ETH:1},BC:{USDT:sharedStart,ETH:1,BTC:0.5}};
    const originalWallets=JSON.parse(JSON.stringify(wallets));
    const events=[];
    const profits=[];
    const applied=[];
    let now=0;
    let failure=null;
    const tags=['A','B','C'];
    const pairs=['ETH_BTC',`ETH_${quoteB}`,`BTC_${quoteC}`];
    const record=(event, details={})=>events.push({event,now,...details});
    function settle(slot,method,quantity){
        if((slot===2 && thirdFails) || (slot===1 && method==='Buy' && wallets.BC.USDT<quantity)) {
            applied.push({slot,method,quantity,accepted:false});return null;
        }
        const price=tickers[slot][method==='Buy'?'Sell':'Buy'];
        const base=slot===2?'BTC':'ETH';
        const quote=slot===0?'BTC':'USDT';
        const wallet=slot===0?wallets.A:wallets.BC;
        const baseExec=method==='Buy'?quantity/price:quantity;
        const quoteExec=method==='Buy'?quantity:quantity*price;
        wallet[base]+=method==='Buy'?baseExec:-baseExec;
        wallet[quote]+=method==='Buy'?-quoteExec*(1+fee):quoteExec*(1-fee);
        applied.push({slot,method,quantity,price,baseExec,quoteExec,fee,accepted:true});
        return `fixture-${tags[slot]}`;
    }
    function lane(slot){
        const tag=tags[slot];
        return {
            GetCurrency:()=>pairs[slot],GetQuoteCurrency:()=>pairs[slot].split('_')[1],
            GetAccount(){
                const w=slot===0?wallets.A:wallets.BC;
                const value={Balance:w[slot===0?'BTC':'USDT'],Stocks:w[slot===2?'BTC':'ETH']};
                record('account',{tag,value});return value;
            },
            GetOrder(){assert.fail('source did not execute a status check in the fixture');},
            Go(method,...args){
                const isMarket=method!=='GetTicker';
                record('dispatch',{tag,method,args});
                if(isMarket){
                    assert.equal(args[0],-1);assert.equal(args[2],pairs[slot]);
                    const appliedNow=applyOnDispatch?settle(slot,method,args[1]):null;
                    return {wait(){const response=applyOnDispatch?appliedNow:settle(slot,method,args[1]);record('wait',{tag,method,response});return response;}};
                }
                return {wait(){record('wait',{tag,method});return tickers[slot];}};
            },
        };
    }
    const exchanges=tags.map((_,i)=>lane(i));
    const context={exchanges,exchange:exchanges[0],_C:f=>f(),Log(){},LogProfit:amount=>profits.push(amount),
        Sleep(ms){record('sleep',{ms});now+=ms;throw end;}};
    try{program.runInNewContext(context,{timeout:1000,contextCodeGeneration:{strings:false,wasm:false}});}catch(error){if(error!==end)failure=String(error);}
    const trueDelta={BTC:wallets.A.BTC+wallets.BC.BTC-originalWallets.A.BTC-originalWallets.BC.BTC,
        ETH:wallets.A.ETH+wallets.BC.ETH-originalWallets.A.ETH-originalWallets.BC.ETH,USDT:wallets.BC.USDT-originalWallets.BC.USDT};
    const trueEquityChange=trueDelta.USDT+trueDelta.BTC*tickers[2].Last+trueDelta.ETH*tickers[1].Last;
    const intents=events.filter(item=>item.event==='dispatch'&&item.method!=='GetTicker');
    assert.deepEqual(intents.map(x=>x.method),reverse?['Buy','Sell','Buy']:['Sell','Buy','Sell']);
    assert.equal(events.filter(item=>item.event==='wait'&&item.method!=='GetTicker').length,3);
    const lastDispatch=events.findIndex(e=>e.event==='dispatch' && e.tag==='C' && e.method!=='GetTicker');
    const firstWait=events.findIndex(e=>e.event==='wait' && e.tag==='A' && e.method!=='GetTicker');
    assert.ok(lastDispatch<firstWait);
    assert.equal(events.at(-1).ms,500);
    assert.equal(failure,null);
    return {scenario,events,applied,orderedSymbols:pairs,sourceProfit:profits.at(-1),trueDelta,trueEquityChange};
}

const fullNoFee=exercise({scenario:'Both shared-wallet snapshots before or after same set of fills; all orders settle before the account reads',applyOnDispatch:true});
const readBetweenLegs=exercise({scenario:'B account read before completion of C leg'});
near(fullNoFee.sourceProfit,fullNoFee.trueEquityChange);
near(readBetweenLegs.trueEquityChange,fullNoFee.trueEquityChange);
near(readBetweenLegs.sourceProfit,readBetweenLegs.trueEquityChange-200.2);
const allFee=exercise({scenario:'All fills before both wallet reads with identical illustrative quote-valued fee',applyOnDispatch:true,fee:0.001});
near(allFee.trueDelta.USDT,-0.4004);
near(allFee.sourceProfit,allFee.trueEquityChange-0.4004);
const failedThird=exercise({scenario:'C returns no ID and never settles',thirdFails:true});
assert.equal(failedThird.events.find(x=>x.event==='wait'&&x.tag==='C'&&x.method==='Sell').response,null);
assert.equal(failedThird.applied.filter(x=>x.accepted).length,2);
near(failedThird.trueDelta.USDT,-200.2);
const insufficient=exercise({scenario:'500 USDT gate passes with 501 but 600.10 order is refused',tickers:highSpend,sharedStart:501});
assert.deepEqual(insufficient.applied.map(x=>x.accepted),[true,false,true]);
near(insufficient.applied[1].quantity,600.1);
const misconfigured=exercise({scenario:'Incorrect separate quote ledgers accepted by the original validation',quoteC:'USD'});
assert.equal(misconfigured.orderedSymbols[2],'BTC_USD');
const reverse=exercise({scenario:'Reverse order side and quote amount control',tickers:reverseTrigger,reverse:true});
near(reverse.applied[0].quantity,0.00489);
near(reverse.applied[2].quantity,0.1*0.0489*40010);
const proof={documentSha256:sha(original),jsSha256:sha(source),fixtureOnly:'Invented quotes, account balances, outcomes and cost assumption drive unmodified teaching source. They show order-accounting boundaries and provide no historical performance.',cases:[fullNoFee,readBetweenLegs,allFee,failedThird,insufficient,misconfigured,reverse]};
const file=path.join(target,'native39-controls.json');fs.writeFileSync(file,JSON.stringify(proof,null,2)+'\n');
console.log('Verified shared-wallet read timing, missing third fill, quote budget and original market-order conventions',sha(fs.readFileSync(file)));
