'use strict';
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {gzipSync,gunzipSync}=require('node:zlib');
const read=name=>fs.readFileSync(path.join(__dirname,name));
const write=(name,content)=>fs.writeFileSync(path.join(__dirname,name),content);
const sha=data=>createHash('sha256').update(data).digest('hex');

const API=200000, FACTOR=100000, STARTING_CASH=10000;
const FEES={taker:.0005,maker:.0002};
class Stop extends Error{}

function replay(input,seed){
    let at=input.begin, bookIndex=0, tradeIndex=0, lastTrade=0;
    let order=null, funds=STARTING_CASH, direction=null, nextId=1;
    const positions=new Map();
    const journal=[], marks=[], commands={}, chart=[];
    let appliedQuote=null, appliedDepth=new Map(), draws=0, random=seed>>>0;
    function count(name){commands[name]=(commands[name]||0)+1;}
    function book(){
        while(bookIndex+1<input.book.length&&input.book[bookIndex+1][0]<=at)bookIndex++;
        const result=input.book[bookIndex];
        assert.ok(result[0]<=at);
        if(result[0]!==appliedQuote){appliedQuote=result[0];appliedDepth=new Map();}
        return result;
    }
    function positionsNow(){
        return [...positions.values()].sort((a,b)=>b.side-a.side).map(p=>[p.side,p.qty,p.price]);
    }
    function nav(bid,ask){
        return positionsNow().reduce((equity,[side,qty,price])=>equity+(side===1?bid-price:price-ask)*qty/FACTOR,funds);
    }
    function mark(){
        const [q,,,values]=book();
        const value=nav(values[2],values[0]);
        const row=[at,q,positionsNow(),value];
        const prev=marks[marks.length-1];
        if(!prev||row[1]!==prev[1]||JSON.stringify(row[2])!==JSON.stringify(prev[2])||Math.abs(row[3]-prev[3])>1e-8)marks.push(row);
    }
    function settle(o,price,qty,kind,proof){
        assert.ok(qty>0&&qty<=o.remaining);
        const fee=qty*price/FACTOR*FEES[kind];
        let gross=0;
        const pSide=o.close?-o.side:o.side;
        const position=positions.get(pSide);
        if(o.close){
            assert.ok(position&&qty<=position.qty);
            gross=(price-position.price)*position.side*qty/FACTOR;
            position.qty-=qty;
            if(!position.qty)positions.delete(pSide);
        }else if(position){
            assert.ok(position.side===o.side);
            position.price=(position.price*position.qty+qty*price)/(position.qty+qty);
            position.qty+=qty;
        }else positions.set(pSide,{side:pSide,price,qty});
        funds+=gross-fee;
        o.remaining-=qty;
        journal.push(['fill',at,o.id,o.side,Number(o.close),price,qty,kind,proof,fee,gross]);
    }
    function signed(row){
        lastTrade=row[5];
        if(!order||order.posted>=at||Boolean(row[4])===(order.side===1))return;
        if(order.side===1?row[5]>=order.limit:row[5]<=order.limit)return;
        const volume=Math.min(order.remaining-order.witnessed,row[6]);
        if(!volume)return;
        order.witnessed+=volume;
        order.witness.push([row[3],volume]);
        if(order.witnessed===order.remaining){
            settle(order,order.limit,order.remaining,'maker',order.witness);
            order=null;
            mark();
        }
    }
    function advance(until){
        const stop=Math.min(until,input.end-1);
        while(tradeIndex<input.tape.length&&input.tape[tradeIndex][0]<=stop){
            const row=input.tape[tradeIndex++];
            at=row[0];
            signed(row);
        }
        at=stop;
        mark();
        if(until>=input.end)throw new Stop();
    }
    function recv(name){count(name);advance(at+API);}
    function submit(side,rawPrice,rawQty){
        recv(side===1?'Buy':'Sell');
        assert.ok(!order);
        const close=direction==='closebuy'||direction==='closesell';
        assert.equal(side,direction==='buy'||direction==='closesell'?1:-1);
        const limit=10*Math.trunc(rawPrice*10+1e-8);
        const qty=10*Math.trunc(rawQty*100+1e-8);
        assert.ok(limit>0&&qty>=0);
        const p=positions.get(-side);
        const collateral=positionsNow().reduce((sum,[,held,entry])=>sum+held*entry/FACTOR,0);
        const reason=qty===0?'precision_zero':
            (close&&(!p||qty>p.qty))?'reduce_side_size':
            (!close&&collateral+qty*limit/FACTOR*(1+FEES.taker)>funds)?'insufficient_margin':null;
        if(reason){
            journal.push(['reject',at,side,Number(close),limit,qty,rawPrice,rawQty,reason]);
            return null;
        }
        const id=nextId++;
        const o={id,side,close,limit,remaining:qty,posted:at,witnessed:0,witness:[]};
        const [visible,venue,receipt,levels]=book();
        assert.ok(at-visible<=1_000_000);
        journal.push(['order',at,id,side,Number(close),limit,qty,rawPrice,rawQty]);
        const k=side===1?0:2;
        for(let j=k;j<levels.length&&o.remaining;j+=4){
            const price=levels[j], total=levels[j+1];
            if(!price||(side===1?price>limit:price<limit))break;
            const key=`${side}:${price}`;
            const consumed=appliedDepth.get(key)||0;
            const qty=Math.min(o.remaining,Math.max(0,total-consumed));
            if(qty>0){
                appliedDepth.set(key,consumed+qty);
                settle(o,price,qty,'taker',[visible,venue,receipt,consumed]);
            }
        }
        if(o.remaining>0){
            order=o;
        }
        mark();
        return id;
    }
    const exchange={
        SetContractType(name){assert.equal(name,'swap'); count('SetContractType');},
        SetPrecision(price,amount){assert.deepEqual([price,amount],[1,2]);count('SetPrecision');},
        SetDirection(value){
            count('SetDirection');
            direction=value;
            journal.push(['direction',at,value]);
        },
        GetAccount(){
            recv('GetAccount');
            const value=book()[3];
            const equity=nav(value[2],value[0]);
            journal.push(['account',at,equity]);
            return {Balance:equity,FrozenBalance:0,Stocks:0};
        },
        GetPosition(){
            recv('GetPosition');
            const list=positionsNow();
            journal.push(['position',at,list]);
            return list.map(([side,qty,price])=>({Type:Number(side<0),Amount:qty/1000,Price:price/100}));
        },
        GetOrders(){
            recv('GetOrders');
            journal.push(['pending',at,order?.id??null]);
            return order?[{Id:order.id,Price:order.limit/100,Amount:order.remaining/1000}]:[];
        },
        GetDepth(){
            recv('GetDepth');
            const q=book();
            const values=q[3];
            journal.push(['depth',at,q[0],values[0],values[2],values[4],values[6]]);
            const rows=[[],[]];
            for(let i=0;i<values.length;i+=4){
                for(let side=0;side<2;side++){
                    const price=values[i+2*side];
                    const size=values[i+2*side+1];
                    if(price&&size)rows[side].push({Price:price/100,Amount:size/1000});
                }
            }
            return {Asks:rows[0],Bids:rows[1]};
        },
        CancelOrder(id){
            recv('CancelOrder');
            if(!order||order.id!==id)return false;
            journal.push(['cancel',at,id]);
            order=null;
            return true;
        },
        Buy(price,qty){return submit(1,price,qty);},
        Sell(price,qty){return submit(-1,price,qty);},
    };
    const generator=Object.create(Math);
    generator.random=()=>{
        random^=random<<13;random^=random>>>17;random^=random<<5;draws++;
        const value=(random>>>0)/4294967296;
        journal.push(['rng',at,draws,value]);
        return value;
    };
    advance(input.begin);
    const ctx=vm.createContext({exchange,Math:generator,_C(fn,...args){return fn(...args);},
        _D(){return new Date(at/1000).toISOString();},IsVirtual(){return true;},
        _G(){throw Error('Virtual branch must remain independent of persistent state');},
        Sleep(ms){assert.ok(Number.isFinite(ms)&&ms>0);advance(at+ms*1000);},
        Log(){},LogStatus(){},LogProfit(pnl){chart.push([at,pnl]);},...input.arguments,
    });
    const config={timeout:100000,contextCodeGeneration:{strings:false,wasm:false}};
    vm.runInContext(input.source,ctx,config);
    try{
        vm.runInContext('main();',ctx,config);
        throw new Error('Source main returned before cutoff.');
    }catch(error){if(!(error instanceof Stop))throw error;}
    const quotes=book()[3];
    return {seed,commands,draws,journal,marks,chart,terminal:{time:at,funds,positions:positionsNow(),pending:order?.id??null,
        bid:quotes[2],ask:quotes[0],nav:nav(quotes[2],quotes[0]),lastTrade}, finalSourceRatio:ctx.ratio};
}

try{
    const raw=read('r55-5631-btcperp-input.json.gz');
    const input=JSON.parse(gunzipSync(raw));
    assert.equal(sha(input.source),input.source_sha256);
    const results=[0x51d739a1,0x04c2bb81].map(seed=>replay(input,seed));
    const out={input_sha256:sha(raw),worker_sha256:sha(read('replay_r55_5631_btcperp.cjs')),source_sha256:input.source_sha256,results};
    write(process.argv[2]||'r55-5631-receipt.json.gz',gzipSync(JSON.stringify(out)));
}catch(error){
    write('r55-5631-runtime.txt',String(error.stack||error));
    process.exitCode=1;
}
