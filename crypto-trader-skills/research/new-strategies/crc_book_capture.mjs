import {createWriteStream, existsSync, mkdirSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {once} from "node:events";
const folder="F:/Trade-research-scratch/crc-book-dec03";
const names=["BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD"];
const endpoint="wss://socket-ind-pub.testnet.deltaex.org";
const begin=Date.parse("2026-12-03T17:34:00Z"),end=Date.parse("2026-12-03T17:37:07Z");
if(Date.now()>=begin-15000)throw Error("Late enrollment");
mkdirSync(folder,{recursive:true});
const out=createWriteStream(join(folder,"original.jsonl"),{flags:"wx"});
await once(out,"open");
let seq=0,bytes=0,finishing=false;
const put=(record)=>{
 const line=JSON.stringify({n:++seq,received_ms:Date.now(),...record})+"\n";
 bytes+=Buffer.byteLength(line);
 out.write(line);
};
const ws=new WebSocket(endpoint);
const stop=(reason)=>{
 if(finishing)return;
 finishing=true;clearInterval(timer);
 put({event:"end",reason});
 try{ws.close();}catch{}
 out.end(()=>{writeFileSync(join(folder,"terminal.json"),JSON.stringify({reason,seq,bytes,end:Date.now()}),{flag:"wx"});process.exit(0);});
};
const timer=setInterval(()=>{
 if(Date.now()>=end)stop("duration");
 else if(bytes>=128*1024*1024)stop("capacity");
 else if(existsSync(join(folder,"STOP")))stop("owner_stop");
},100);
ws.onopen=()=>{
 put({event:"open",endpoint});
 ws.send(JSON.stringify({type:"subscribe",payload:{channels:["ob_l1","ob_updates"].map(name=>({name,symbols:names}))}}));
};
ws.onmessage=({data})=>{
 if(finishing)return;
 try{put({message:JSON.parse(data)});}catch{stop("invalid_json");}
};
ws.onclose=()=>stop("disconnect");
ws.onerror=()=>stop("socket_error");
