import {readFileSync} from "node:fs";
import {gunzipSync,crc32} from "node:zlib";
import assert from "node:assert/strict";
const read = (name) => gunzipSync(readFileSync(new URL(name,import.meta.url))).toString("utf8");
const report = JSON.parse(read("crc_book_results.json.gz"));
const records = read("crc_book_original.jsonl.gz").trimEnd().split("\n").map(JSON.parse);
const data = new Map(Object.keys(report.tick_sizes).map(s=>[s,{sides:null,seq:null,ts:0,l1:[],full:[]}]));
const number = (value)=>Number(value);
let subscribed=Infinity,stop=Infinity;
for(const r of records){
 const m=r.message;
 if(!m){if(r.event==="end")stop=r.received_ms;continue;}
 if(m.type==="error"){stop=r.received_ms;break;}
 if(m.type==="subscriptions"){
   const ok=["ob_l1","ob_updates"].every(ch=>m.channels.some(c=>c.name===ch&&c.symbols.length===data.size&&c.symbols.every(s=>data.has(s))));
   if(ok)subscribed=r.received_ms;
 }
 if(!data.has(m.sy))continue;
 const slot=data.get(m.sy),row={n:r.n,at:r.received_ms,ts:m.ts,lts:m.lts??m.ts,top:null};
 if(m.type==="ob_l1"){
   row.top=[m.bp,m.ap,m.bs,m.as].map(number);
   const last=slot.l1.at(-1);
   if(last&&(row.ts<last.ts||row.lts<last.lts))row.top=null;
   slot.l1.push(row);
 }else if(m.type==="ob_updates"){
   let valid=false;
   if(m.action==="snapshot"){slot.sides=[new Map(),new Map()];slot.seq=m.seq-1;slot.ts=0;}
   if(slot.sides&&m.seq===slot.seq+1&&m.ts>=slot.ts){
     const halves=[],top=[];
     for(const [i,levels] of [m.a,m.b].entries()){
       const book=slot.sides[i],seen=new Set();
       for(const [px,size] of levels){
         const key=Number(px);
         assert(!seen.has(key)&&key>0&&Number(size)>=0);seen.add(key);
         if(Number(size)===0)book.delete(key);else book.set(key,[px,size]);
       }
       const keys=Array.from(book.keys()).sort((a,b)=>i?b-a:a-b).slice(0,10);
       halves.push(keys.map(k=>book.get(k).join(":")).join(","));
       top.push(keys.length?book.get(keys[0]).map(number):null);
     }
     if(top.every(Boolean)&&top[1][0]<top[0][0]&&crc32(halves.join("|"))===(Number(m.cs)>>>0)){
       valid=true;row.top=[top[1][0],top[0][0],top[1][1],top[0][1]];slot.ts=m.ts;slot.seq=m.seq;
     }
   }
   if(!valid){slot.sides=null;slot.seq=null;}
   slot.full.push(row);
 }
}
let examined=0;
for(const win of report.events){
 const u=win.t,[lo,hi]=win.offset_ms;
 for(const [s,slot] of data){
   const expected=win.coins[s],tick=Number(report.tick_sizes[s]);
   const select=arr=>{
     if(subscribed+1+hi>=u*1000||stop+lo<=u*1000)return [];
     const available=arr.filter(v=>v.at+lo<=u*1000);
     const certain=available.findLastIndex(v=>v.at+1+hi<u*1000);
     return certain<0?[]:available.slice(certain);
   };
   const q=select(slot.l1),d=select(slot.full);
   const ok=r=>r.top&&r.ts>=u*1e6-3e6&&r.ts<=u*1e6&&r.lts<=r.ts&&r.ts/1000<=r.at+lo&&
     r.top[0]>0&&r.top[0]<r.top[1]&&r.top[2]>=3&&r.top[3]>=3&&
     r.top.slice(0,2).every(x=>Math.abs(x/tick-Math.round(x/tick))<1e-5);
   const l1=!!q.length&&q.every(ok),change=l1&&q.every(r=>r.lts>=u*1e6-3e6&&r.lts<=u*1e6);
   const depth=!!d.length&&d.every(ok),both=l1&&depth&&q.every(x=>d.every(y=>x.top.every((a,i)=>a===y.top[i])));
   assert.deepEqual({l1,change,depth,both,fresh_by_publication_only:both&&!change,l1_seq:q.map(x=>x.n),full_seq:d.map(x=>x.n)},expected);
   examined++;
 }
}
console.log(examined,"symbol-seconds verified independently with Node order books and CRC32.");
