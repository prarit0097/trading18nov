// Public trades and L1 quotes for comparing passive proposals with observed market activity.
// Usage: node passive_microtape.mjs LOCAL_DIRECTORY DURATION_SECONDS [MAX_UNCOMPRESSED_MIB]
import { createHash, randomUUID } from 'node:crypto';
import { closeSync, fsyncSync, mkdirSync, openSync, readFileSync, renameSync, statfsSync,
  unlinkSync, writeFileSync, writeSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';

const endpoint = 'wss://socket-ind-pub.testnet.deltaex.org';
const symbols = ['BTCUSD','ETHUSD','SOLUSD','XRPUSD'];
const channels = ['trades','ob_l1','mark_price'];
const segment = 300000;
const stamp = v => Number.isSafeInteger(v) && v > 0;
const pos = v => v !== null && Number.isFinite(Number(v)) && Number(v) > 0;
const digest = data => createHash('sha256').update(data).digest('hex');

export function decode(e, receivedMs) {
  const symbol=e?.type==='mark_price' && e.sy?.startsWith('MARK:') ? e.sy.slice(5) : e?.sy;
  if (!symbols.includes(symbol) || !stamp(e.ts)) return null;
  const base = {symbol, received_ms:receivedMs, publish_us:e.ts};
  if(e.type==='mark_price' && pos(e.p))
    return {...base,kind:'mark',exchange_us:e.ts,price:e.p};
  if (e.type === 'trades' && stamp(e.t) && pos(e.p) && pos(e.s) && ['m','t'].includes(e.r)) {
    const id = e.trade_id ?? e.id ?? null;
    return {...base, kind:'trade', exchange_us:e.t, price:e.p, contracts:e.s,
      aggressor:e.r === 't' ? 'buy' : 'sell', buyer_role:e.r, exchange_id:id === null ? null : String(id)};
  }
  if (e.type === 'ob_l1' && stamp(e.lts) && [e.bp,e.ap,e.bs,e.as].every(pos) && +e.bp <= +e.ap) {
    return {...base, kind:'book', exchange_us:e.lts, bid:e.bp, bid_contracts:e.bs, ask:e.ap, ask_contracts:e.as};
  }
  return null;
}

async function main([directory, duration, maxMiB='96']) {
  if (!directory || !Number.isInteger(+duration) || +duration<1 || +duration>7200 ||
      !Number.isInteger(+maxMiB) || +maxMiB<1 || +maxMiB>512) {
    throw Error('Expected a local directory, duration in 1..7200 seconds and optional 1..512 MiB');
  }
  const start=Date.now(), deadline=start+1000*Number(duration), cap=Number(maxMiB)*1024**2;
  const root=join(resolve(directory),`run-${start}-${process.pid}`);
  mkdirSync(root,{recursive:true});
  const counts=Object.fromEntries(symbols.map(s=>[s,{trade:0,book:0,mark:0,ambiguous_repeat:0}]));
  const chunks=[], known=new Map(), bookAt=new Map(), stalled=new Set(), bookKey=new Map(),markKey=new Map();
  const programHash=digest(readFileSync(fileURLToPath(import.meta.url)));
  let fd=null, filename, bucket, rows=0, totalBytes=0, seq=0, connection=0, terminal=null;
  let duplicates=0, snapshots=0, lastReceived=null;
  function health() {
    const info={source:endpoint,channels,symbols,version:1,pid:process.pid,start_ms:start,
      nominal_end_ms:deadline,asof_ms:Date.now(),terminal,connection,counts,duplicates,snapshots_ignored:snapshots,
      chunks,raw_bytes:totalBytes,last_received_ms:lastReceived,program_sha256:programHash,
      exchange_id_note:'Modern trade frames may omit trade ID. observation_seq identifies only this local receipt.',
      freshness:'fresh uses both exchange and publish clocks within [-2s,15s] of receipt; reject disconnected periods, ambiguous prints and stale books.',
      semantics:'Public trade-through and displayed opposite depth cannot establish order execution, queue position or realized account P&L.'};
    const temp=join(root,'status.tmp');
    writeFileSync(temp,JSON.stringify(info));
    renameSync(temp,join(root,'status.json'));
  }
  function finishChunk() {
    if(fd===null)return;
    fsyncSync(fd); closeSync(fd); fd=null;
    const path=join(root,filename), payload=readFileSync(path);
    const packed=gzipSync(payload), target=`${bucket}.jsonl.gz`;
    writeFileSync(join(root,target+'.partial'),packed,{flag:'wx'});
    renameSync(join(root,target+'.partial'),join(root,target));
    chunks.push({file:target,rows,sha256:digest(packed),uncompressed_sha256:digest(payload)});
    unlinkSync(path);
    health();
  }
  function write(row) {
    const t=row.received_ms??Date.now(), period=Math.floor(t/segment)*segment;
    if(bucket!==period || fd===null) {
      finishChunk();
      bucket=period;rows=0;
      const disk=statfsSync(root);
      if(disk.bavail*disk.bsize < 2*cap+16*1024**2) throw Error('Disk reserve reached');
      filename=`${bucket}.open.jsonl`;fd=openSync(join(root,filename),'wx');
    }
    const bytes=Buffer.from(JSON.stringify({...row,connection,observation_seq:++seq,received_ms:t})+'\n');
    if(totalBytes+bytes.length>cap) throw Error('Uncompressed byte ceiling reached');
    writeSync(fd,bytes);
    totalBytes+=bytes.length;rows++;
  }
  function control(event,detail={}) { write({kind:'control',event,...detail}); }
  function admit(row) {
    const key=row.kind==='trade' ? (row.exchange_id!==null ?
      JSON.stringify([row.symbol,row.exchange_id]) : JSON.stringify([row.symbol,row.exchange_us,row.price,row.contracts,row.buyer_role])) :
      JSON.stringify([row.publish_us,row.exchange_us,row.bid,row.ask,row.bid_contracts,row.ask_contracts]);
    if(row.kind==='mark'){
      const key=JSON.stringify([row.publish_us,row.price]);
      if(markKey.get(row.symbol)===key){duplicates++;return;}
      markKey.set(row.symbol,key);
    }else if(row.kind==='book'){
      if(bookKey.get(row.symbol)===key){duplicates++;return;}
      bookKey.set(row.symbol,key);
      const prior=bookAt.get(row.symbol);
      if(prior && row.received_ms-prior>15000)control('book_gap',{symbol:row.symbol,after_ms:prior,until_ms:row.received_ms});
      bookAt.set(row.symbol,row.received_ms);stalled.delete(row.symbol);
    }else{
      if(known.has(key)){
        if(row.exchange_id!==null){duplicates++;return;}
        // Distinct matches can share a microsecond, price, role and size. Retain ambiguity for downstream bounds.
        row.ambiguous_repeat=true; counts[row.symbol].ambiguous_repeat++;
      }
      known.set(key,row.received_ms);
    }
    row.fresh=[row.exchange_us,row.publish_us].every(u=>row.received_ms-u/1000>=-2000 && row.received_ms-u/1000<=15000);
    const first=counts[row.symbol][row.kind]===0;
    write(row);
    counts[row.symbol][row.kind]++;
    if(first)console.log(JSON.stringify({first_observation:row}));
  }
  function connectionRun() {
    return new Promise((done,reject)=>{
      const sock=new WebSocket(endpoint);
      let ended=false, opened=false, last=Date.now();
      const finish=(reason,error)=>{
        if(ended)return;
        ended=true; clearInterval(timer);
        try{sock.close();}catch{}
        if(error){reject(error);return;}
        try{control('connection_end',{reason,last_message_ms:last});}catch(e){reject(e);return;}
        done();
      };
      const timer=setInterval(()=>{
        try{
          const now=Date.now();
          if(now>=deadline || terminal){finish('end');return;}
          if(now-last>25000){finish('no_frames_25s');return;}
          for(const [s,t] of bookAt)if(now-t>15000 && !stalled.has(s)){
            stalled.add(s);control('book_stale',{symbol:s,last_receipt_ms:t});
          }
        }catch(e){finish('error',e);}
      },1000);
      sock.onopen=()=>{
        if(ended)return;
        try {
          opened=true; connection++;last=Date.now();bookKey.clear();markKey.clear();
          control('connection_open',{previous_frame_ms:lastReceived});
          sock.send(JSON.stringify({type:'subscribe',payload:{channels:channels.map(name=>({
            name,symbols:name==='mark_price' ? symbols.map(s=>'MARK:'+s) : symbols}))}}));
        }catch(e){finish('error',e);}
      };
      sock.onmessage=evt=>{
        if(ended || !opened)return;
        try{
          last=lastReceived=Date.now();
          const e=JSON.parse(evt.data);
          if(typeof e.type==='string' && (e.type.includes('snapshot') || e.action==='snapshot')){
            snapshots++;control('snapshot_excluded',{channel:e.type});return;
          }
          if(e.type==='subscriptions'){control('subscribed',{channels:e.channels});return;}
          if(e.type==='error'){control('subscription_error');finish('subscription_error');return;}
          const row=decode(e,last);
          if(row)admit(row);
          else if(channels.includes(e.type))control('invalid_market_message',{channel:e.type,symbol:e.sy??null});
        }catch(e){finish('error',e);}
      };
      sock.onerror=()=>finish('socket_error');
      sock.onclose=()=>finish('socket_closed');
    });
  }
  process.once('SIGINT',()=>{terminal='interrupted';});
  process.once('SIGTERM',()=>{terminal='interrupted';});
  console.log(JSON.stringify({root,pid:process.pid,start_ms:start,deadline_ms:deadline,cap}));
  health();
  const timer=setInterval(()=>{
    try {
      health();
      const cutoff=Date.now()-600000;
      for(const [k,t] of known)if(t<cutoff)known.delete(k);
    }catch{terminal='status_write_failed';}
  },5000);
  try{
    while(!terminal && Date.now()<deadline){
      await connectionRun();
      if(!terminal && Date.now()<deadline)await delay(Math.min(2000,deadline-Date.now()));
    }
    terminal ||= 'duration_reached';
  }catch(e){terminal=e.message;process.exitCode=1;}
  finally{clearInterval(timer);finishChunk();health();console.log(JSON.stringify({terminal,counts,root}));}
}
if (process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  main(process.argv.slice(2)).catch(e=>{console.error(e.message);process.exitCode=1;});
}
