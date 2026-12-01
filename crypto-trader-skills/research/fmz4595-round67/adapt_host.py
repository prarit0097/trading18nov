from pathlib import Path
import re

root=Path(__file__).resolve().parent
base=root.parent.parent/"round63"/"eth4910"/"replay4910.cjs"
text=base.read_text(encoding="utf8")
text=text.replace("const START = 1.6, FACE_CENTS = 1000, LEVERAGE = 5;","const START = .1, FACE_CENTS = 1000, LEVERAGE = 10;")
text=text.replace("const DAY = 86_400_000, HALF = 1_800_000, VIEW_LAG=100;","const DAY=86_400_000, HOUR=3_600_000, MINUTE=60_000, VIEW_LAG=100;")
text=text.replace("-.05*v","-.0075*v")
text=text.replace("let oid=0, cycle=0,","let oid=0, cycle=0,")
records=r'''
    function add(bar,row) {
        if(!bar) return [...row];
        bar[1]=Math.max(bar[1],row[1]);
        bar[2]=Math.min(bar[2],row[2]);
        bar[3]=row[3];
        bar[4]+=row[4];
        return bar;
    }
    function build(period){
        const phase=period===DAY?horizon:0;
        const history=new Map(), beforeMinute=new Map();
        let start=-1, bar=null, n=0;
        for(const [t,row] of input.minutes){
            const key=Math.floor((t-phase)/period)*period+phase;
            if(start!==key){
                if(n===period/MINUTE)history.set(start,bar);
                start=key; bar=null; n=0;
            }
            if(t>=begin-HOUR&&t<=end)beforeMinute.set(t,bar?[...bar]:null);
            bar=add(bar,row); n++;
        }
        if(n===period/MINUTE)history.set(start,bar);
        return {history,beforeMinute,phase};
    }
    const views=new Map([[DAY,build(DAY)],[HOUR,build(HOUR)]]);
    function cutoffTrade(t) {
        let lo=0, hi=trades.length;
        while(lo<hi) {
            const m=(lo+hi)>>1;
            if(trades[m][0]<=t)lo=m+1;
            else hi=m;
        }
        return lo-1;
    }
    function barRecord(t,row) {
        assert.ok(row);
        const [o,h,l,c,v]=row;
        return {Time:t,Open:o/100,High:h/100,Low:l/100,Close:c/100,Volume:v};
    }
    function records(period){
        receive('GetRecords');
        const edge=at-VIEW_LAG;
        const {history,beforeMinute,phase}=views.get(period);
        const current=Math.floor((edge-phase)/period)*period+phase;
        const minute=Math.floor(edge/MINUTE)*MINUTE;
        const past=[];
        const numBars=period===DAY?42:200;
        for(let i=numBars;i>0;i--){
            const t=current-i*period, row=history.get(t);
            if(row) past.push(barRecord(t,row));
        }
        assert.ok(past.length>30);
        assert.ok(beforeMinute.has(minute));
        let partial=beforeMinute.get(minute);
        partial=partial?[...partial]:null;
        const latest=cutoffTrade(edge);
        assert.ok(latest>=0);
        for(let i=cutoffTrade(minute-1)+1;i<=latest;i++){
            const t=trades[i];
            partial=add(partial,[t[3],t[3],t[3],t[3],t[4]]);
        }
        if(!partial){
            const px=trades[latest][3];
            partial=[px,px,px,px,0];
        }
        past.push(barRecord(current,partial));
        return past;
    }
'''
old=r"    function records\(period\)\{[\s\S]*?\n    advance\(begin\);"
text,n=re.subn(old,records+"\n    advance(begin);",text,count=1)
assert n==1
text=text.replace("const ex=Object.freeze({","const ex=Object.freeze({\n        GetName(){return 'Futures_OKCoin';}, GetCurrency(){return 'ETH_USD';}, SetRate(r){assert.equal(r,1);},")
text=text.replace("return {Buy:tick[1][0][0]/100,Sell:tick[2][0][0]/100,Last:BBO(tick)/100};",
                  "const trade=trades[cutoffTrade(at-VIEW_LAG)]; assert.ok(trade); return {Buy:tick[1][0][0]/100,Sell:tick[2][0][0]/100,Last:trade[3]/100};")
st=text.index("    const host=vm.createContext(")
en=text.index("    try {\n        vm.runInContext",st)
host=r'''
    const host=vm.createContext({...input.arguments,exchange:ex,PERIOD_D1:86400,PERIOD_H1:3600,PERIOD_M30:1800,
        PERIOD_M15:900,PERIOD_M5:300,PERIOD_M1:60,PD_SHORT:1,PD_LONG:0,
        _N:(x,n)=>Math.trunc(x*10**n)/10**n,
        _C:(api,...args)=>api(...args),
        Log(...args){if(typeof args[0]==='string'&&(args[0].includes("入场")||args[0].includes("离场")||args[0].includes("止损")))log.push(['strategy_log',at,args]);},
        Sleep(ms){
            assert.ok(ms===1000||ms===2000);
            if(trace.at(-1)?.[1]!==host.CmiVal)trace.push([at,host.CmiVal,host.LastBarTime]);
            advance(at+ms);
        },
    },{codeGeneration:{strings:false,wasm:false}});
    vm.runInContext(input.ta,host,{timeout:1000});
    const nativeRecords=records;
'''
text=text[:st]+host+text[en:]
text=text.replace("GetRecords:records,","GetRecords:period=>records(period*1000),")
text=text.replace("    const nativeRecords=records;","")
text=text.replace("const raw=fs.readFileSync('input4910.json.gz');","const raw=fs.readFileSync('input4595.json.gz');")
text=text.replace("deep4910.json","deep4595.json")
text=text.replace("const configs=[[100,57_600_000],[50,57_600_000],[200,57_600_000],[100,0]];",
                  "const configs=[[100,57_600_000],[50,57_600_000],[200,57_600_000],[100,0]];")
text=text.replace("receipt4910.json.gz","receipt4595.json.gz").replace("error4910.txt","error4595.txt")
(root/"replay.cjs").write_text(text,encoding="utf8")
