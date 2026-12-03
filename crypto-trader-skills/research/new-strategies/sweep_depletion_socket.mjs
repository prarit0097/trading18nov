import { openSync,writeSync,fsyncSync,closeSync,writeFileSync,existsSync } from 'node:fs';
import { join } from 'node:path';

const folder=process.argv[2], output=join(folder,'native.jsonl'), fd=openSync(output,'wx');
const symbols=['BTCUSD','ETHUSD','SOLUSD','XRPUSD','DOGEUSD'];
const end=Date.parse('2026-12-03T19:30:43Z');
if(Date.now()>Date.parse('2026-12-03T19:07:04Z'))throw Error('Missed enrollment');
let sequence=0,bytes=0,closed=false;
function put(event) {
  const row=JSON.stringify({sequence:sequence++,wall_ms:Date.now(),mono_us:Number(process.hrtime.bigint()/1000n),message:event})+'\n';
  bytes+=Buffer.byteLength(row);writeSync(fd,row);
}
const endpoint='wss://socket-ind-pub.testnet.deltaex.org';put({type:'start',symbols,endpoint,end});
const socket=new WebSocket(endpoint);
function finish(reason) {
  if(closed)return;closed=true;clearInterval(timer);put({type:'stop',reason});fsyncSync(fd);closeSync(fd);
  writeFileSync(join(folder,'terminal.json'),JSON.stringify({reason,records:sequence,bytes,wall_ms:Date.now()}),{flag:'wx'});
  try{socket.close()}catch{}
}
const timer=setInterval(()=>{if(existsSync(join(folder,'STOP')))finish('owner_or_quota_stop');else if(Date.now()>=end)finish('deadline');else if(bytes>120*1024**2)finish('size_bound');else fsyncSync(fd)},250);
socket.onopen=()=>{put({type:'open'});socket.send(JSON.stringify({type:'subscribe',payload:{channels:[{name:'ob_l2',symbols},{name:'mark_price',symbols:symbols.map(s=>'MARK:'+s)}]}}))};
socket.onmessage=e=>{if(!closed)try{put(JSON.parse(e.data))}catch{finish('invalid_json')}};
socket.onerror=()=>finish('socket_error');socket.onclose=()=>finish('socket_closed');
