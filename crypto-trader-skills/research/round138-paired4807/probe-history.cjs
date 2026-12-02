const fs = require('node:fs');
const assert = require('node:assert/strict');
const Module = require('node:module');
const [runner, engine, source, feed, output, phase] = process.argv.slice(2);
assert(['baseline','entry','fork','after','after-join'].includes(phase),phase);
let script = fs.readFileSync(runner,'utf8');

// Inject an isolated API diagnostic into the verified harness, never the strategy source.
const diagnostics = [
  "const phase="+JSON.stringify(phase)+";",
  "const probeTrace=[];",
  "const probe=Symbol('isolated history fork');",
  "const read=(label,call)=>{const attempt={label,before:clock()};try{attempt.value=call();}catch(e){attempt.error=String(e);}attempt.after=clock();probeTrace.push(attempt);};",
  "const getters=(label)=>{for (const [i,ex] of c.exchanges.entries()){",
  "const v=venues[i]; read(label+' '+v+' HistoryOrders',()=>ex.GetHistoryOrders('BTC_USDT',start,100));",
  "read(label+' '+v+' HistoryOrdersNoArgs',()=>ex.GetHistoryOrders());",
  "read(label+' '+v+' OpenOrders',()=>ex.GetOrders());",
  "}};",
  "const ctxSurface={own:Object.keys(ctx),prototype:Object.getOwnPropertyNames(Object.getPrototypeOf(ctx)),scope:Object.keys(c).filter(k=>/order|snapshot|report/i.test(k))};",
  "if (phase==='entry') getters('pre-source');",
].join('\n');
const swap=(a,b)=>{assert.equal(script.split(a).length,2,a);script=script.replace(a,b);};
swap("    const limit=Symbol('fixed cutoff');","    const limit=Symbol('fixed cutoff');\n"+diagnostics);
swap("          e.end=clock();e.result=result;","          e.end=clock();e.result=result;\n          if (phase==='fork' && (method==='Buy'||method==='Sell') && orderCalls.length===2) throw probe;");
swap("      reason=error===limit?", "      reason=error===probe?'isolated history fork':error===limit?");
swap("    const joined=JSON.parse(ctx.Join());",[
  "const terminalSourceClock=clock();",
  "if (phase==='fork'||phase==='after') getters('post-source pre-Join');",
  "const beforeJoinClock=clock();",
  "const joined=JSON.parse(ctx.Join());",
  "if (phase==='after-join') getters('post-Join');",
  "const joinedClock=clock();",
].join('\n'));
swap("      funded,parameters,start,end,available,requests,operations,orderCalls,logs,reason,joined,",
     "      funded,parameters,start,end,available,requests,operations,orderCalls,logs,reason,joined,"+
     "\n      phase,terminalSourceClock,beforeJoinClock,joinedClock,ctxSurface,probeTrace,");
swap("    console.log(JSON.stringify({","    if (false) console.log(JSON.stringify({");
swap("assert(['fixed cutoff','FMZ native EOF'].includes(reason)","assert(['fixed cutoff','FMZ native EOF','isolated history fork'].includes(reason)");
const main=new Module(runner,module);
main.filename=runner;
main.paths=module.paths;
process.argv=[process.argv[0],runner,engine,source,feed,output];
process.env.TZ='UTC';
main._compile(script, runner);
