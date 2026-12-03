import fs from 'node:fs';
import {join} from 'node:path';
const dir=process.argv[2], begin=Date.parse('2026-12-03T20:51:45Z'), end=Date.parse('2026-12-03T20:57:03Z');
if(Date.now()>begin || Date.now()<begin-2200)throw Error('Outside registered public enrollment');
const fd=fs.openSync(join(dir,'wire.jsonl'),'wx');let seq=0,bytes=0,done=false;
const put=(e,kind,msg={})=>{if(done)return;const b=JSON.stringify({seq:seq++,ms:Date.now(),mono_us:Number(process.hrtime.bigint()/1000n),e,kind,msg})+'\n';bytes+=Buffer.byteLength(b);fs.writeSync(fd,b);};
const endpoints={coinbase:'wss://ws-feed.exchange.coinbase.com',kraken:'wss://ws.kraken.com/v2'};
const requests={coinbase:{type:'subscribe',product_ids:['BTC-USD','ETH-USD'],channels:['ticker']},kraken:{method:'subscribe',params:{channel:'ticker',symbol:['BTC/USD','ETH/USD'],event_trigger:'bbo',snapshot:true},req_id:1203}};
let sockets=[];
function finish(reason){if(done)return;put('both','terminal',{reason});done=true;clearInterval(timer);fs.fsyncSync(fd);fs.closeSync(fd);fs.writeFileSync(join(dir,'socket-end.json'),JSON.stringify({reason,bytes,records:seq,end_ms:Date.now()}),{flag:'wx'});for(const socket of sockets){try{socket.close()}catch{}}setTimeout(()=>process.exit(0),600);}
const timer=setInterval(()=>{if(fs.existsSync(join(dir,'STOP')))finish('owner_or_quota');else if(Date.now()>=end)finish('deadline');else if(bytes>32*1024**2)finish('size_bound');else fs.fsyncSync(fd);},200);
put('both','start',{endpoints,requests,begin,end});
for(const [e,url] of Object.entries(endpoints)){
 const s=new WebSocket(url);sockets.push(s);s.onopen=()=>{put(e,'open');s.send(JSON.stringify(requests[e]));};
 s.onmessage=({data})=>{try{put(e,'message',JSON.parse(data));}catch{put(e,'parse_error');s.close();}};s.onerror=()=>put(e,'error');s.onclose=(evt)=>put(e,'close',{code:evt.code});
}
