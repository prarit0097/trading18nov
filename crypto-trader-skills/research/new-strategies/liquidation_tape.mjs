// Public Bybit USD-linear liquidation events, with Delta-compatible receipt and chunk fields.
import {createHash} from 'node:crypto';
import {appendFileSync, existsSync, mkdirSync, readFileSync, renameSync, unlinkSync, writeFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {gzipSync} from 'node:zlib';
import {setTimeout as sleep} from 'node:timers/promises';

export const SOURCE='wss://stream.bybit.com/v5/public/linear';
export const PAIRS=['BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT'];
export const TOPICS=PAIRS.map(s=>'allLiquidation.'+s);
const digest=b=>createHash('sha256').update(b).digest('hex');
const stamp=n=>Number.isSafeInteger(n)&&n>0;
const quantity=x=>typeof x==='string'&&/^\d+(\.\d+)?$/.test(x)&&Number.isFinite(+x)&&+x>0;

export function decode(msg, received){
  if(!TOPICS.includes(msg.topic)||msg.type!=='snapshot'||!stamp(msg.ts)||!Array.isArray(msg.data))
    throw Error('Invalid Bybit market envelope');
  return msg.data.map((raw,index)=>{
    if(!raw||'allLiquidation.'+raw.s!==msg.topic||!stamp(raw.T)||!['Buy','Sell'].includes(raw.S)||
       !quantity(raw.v)||!quantity(raw.p))throw Error('Invalid liquidation item');
    return {kind:'liquidation',symbol:raw.s.slice(0,-1),source_symbol:raw.s,raw_item:raw,
      source_position_side:raw.S,liquidated_position:raw.S==='Buy'?'long':'short',
      executed_size:raw.v,bankruptcy_price:raw.p,exchange_us:raw.T*1000,publish_us:msg.ts*1000,
      frame_item_index:index,exchange_id:null,source_sequence:null,
      fresh:[raw.T,msg.ts].every(t=>received>=t&&received-t<=3000)};
  });
}

export function acknowledges(msg,op,id){
  return msg.success===true&&msg.op===op&&msg.req_id===id&&
    (op!=='ping'||msg.ret_msg==='pong')&&typeof msg.conn_id==='string'&&msg.conn_id.length>0;
}

async function main([directory,seconds,megabytes='32']){
  if(!directory||!Number.isInteger(+seconds)||+seconds<1||+seconds>7200||
    !Number.isInteger(+megabytes)||+megabytes<1||+megabytes>128)throw Error('Expected directory, 1–7200 seconds and 1–128 MiB');
  const start=Date.now(), end=start+1000*Number(seconds), cap=Number(megabytes)*1024*1024;
  const root=join(resolve(directory),`run-${start}-${process.pid}`);
  if(existsSync(root))throw Error('Run already exists');
  mkdirSync(root,{recursive:true});
  const chunks=[],counts=Object.fromEntries(PAIRS.map(p=>[p,0])),seen=new Map();
  const version=digest(readFileSync(fileURLToPath(import.meta.url)));
  let connection=0,sequence=0,frames=0,bytes=0,terminal=null,acked=false,lastProof=null,remote=null;
  let bucket=null,rows=0,lastReceived=null,lastError=null;
  function health(){
    const data={source:SOURCE,symbols:PAIRS,channels:TOPICS,version:1,program_sha256:version,start_ms:start,
      nominal_end_ms:end,asof_ms:Date.now(),terminal,connection,acknowledged:acked,remote_connection:remote,
      last_liveness_ms:lastProof,last_received_ms:lastReceived,counts,chunks,raw_bytes:bytes,last_error:lastError,
      max_raw_bytes:cap,source_sequence_available:false,empty_intervals_prove_zero_liquidations:false};
    writeFileSync(join(root,'status.tmp'),JSON.stringify(data));
    renameSync(join(root,'status.tmp'),join(root,'status.json'));
  }
  function seal(){
    if(bucket===null)return;
    const open=join(root,`${bucket}.open`),file=`${bucket}.jsonl.gz`,raw=readFileSync(open),packed=gzipSync(raw);
    writeFileSync(join(root,file+'.partial'),packed);
    renameSync(join(root,file+'.partial'),join(root,file));
    chunks.push({file,rows,sha256:digest(packed),uncompressed_sha256:digest(raw)});
    unlinkSync(open);bucket=null;rows=0;health();
  }
  function writeBatch(events,now=Date.now()){
    const minute=Math.floor(now/300000)*300000;
    if(bucket!==null&&minute!==bucket)seal();
    const lines=events.map((r,i)=>JSON.stringify({...r,received_ms:now,connection,observation_seq:sequence+i+1})+'\n').join('');
    const added=Buffer.byteLength(lines);
    if(bytes+added>cap){terminal='byte_cap';return false;}
    bucket=minute;
    appendFileSync(join(root,`${minute}.open`),lines);
    sequence+=events.length;bytes+=added;rows+=events.length;
    return true;
  }
  const control=(event,detail={},now=Date.now())=>writeBatch([{kind:'control',event,...detail}],now);
  async function session(){
    connection++;acked=false;lastProof=null;remote=null;
    return new Promise(done=>{
      let finished=false,opened=0,pending=null,lastPing=0;
      const sub='sub-'+connection,began=Date.now(),ws=new WebSocket(SOURCE);
      function finish(why){
        if(finished)return;
        finished=true;clearInterval(timer);acked=false;
        try{ws.close();}catch{}
        control('connection_end',{reason:why,last_proven_alive_ms:lastProof,remote_conn_id:remote});
        health();done();
      }
      function ping(){
        lastPing=Date.now();pending='ping-'+connection+'-'+lastPing;
        ws.send(JSON.stringify({op:'ping',req_id:pending}));
        control('ping_sent',{req_id:pending});
      }
      const timer=setInterval(()=>{
        const now=Date.now();
        if(now>=end||terminal){finish('scheduled_end_or_cap');return;}
        if(!acked&&now-began>10000){finish('open_or_ack_timeout');return;}
        if(pending&&now-lastPing>10000){finish('heartbeat_timeout');return;}
        if(acked&&!pending&&now-lastPing>=20000)ping();
      },500);
      control('connection_attempt');
      ws.onopen=()=>{
        if(finished)return;
        opened=Date.now();control('connection_open');
        ws.send(JSON.stringify({op:'subscribe',req_id:sub,args:TOPICS}));
        control('subscribe_sent',{req_id:sub,topics:TOPICS});health();
      };
      ws.onmessage=e=>{
        if(finished||!opened)return;
        const now=Date.now();
        if(now>=end||terminal){finish('scheduled_end_or_cap');return;}
        lastReceived=now;
        try{
          const raw=e.data,m=JSON.parse(raw),frame=++frames;
          if(m.op==='subscribe'){
            if(acked||!acknowledges(m,'subscribe',sub)){control('invalid_ack',{raw:m});finish('invalid_ack');return;}
            acked=true;remote=m.conn_id;lastProof=now;control('subscribed',{raw:m,topics:TOPICS});ping();health();return;
          }
          if(m.op==='ping'){
            if(!acked||!pending||!acknowledges(m,'ping',pending)||m.conn_id!==remote){
              control('invalid_pong',{raw:m});finish('invalid_pong');return;
            }
            control('pong',{raw:m,round_trip_ms:now-lastPing});pending=null;lastProof=now;health();return;
          }
          if(!acked){control('pre_ack_frame',{frame_sha256:digest(raw)});return;}
          const events=decode(m,now),hash=digest(raw);
          const batch=[{kind:'frame',frame,frame_sha256:hash,wire_text:raw}];
          for(const event of events){
            const key=JSON.stringify([event.source_symbol,event.raw_item.T,event.raw_item.S,event.executed_size,event.bankruptcy_price]);
            event.ambiguous_repeat=seen.has(key);
            seen.set(key,now);
            batch.push({...event,frame,frame_sha256:hash,remote_conn_id:remote});
          }
          if(!writeBatch(batch,now)) {finish('byte_cap');return;}
          for(const row of events)counts[row.source_symbol]++;
          for(const [k,t] of seen)if(t<now-600000)seen.delete(k);
        }catch(err){lastError=String(err.message);control('invalid_frame',{detail:lastError,frame_sha256:digest(String(e.data))});finish('invalid_frame');}
      };
      ws.onerror=()=>finish('socket_error');
      ws.onclose=e=>finish('socket_close_'+e.code);
    });
  }
  process.once('SIGINT',()=>{terminal='interrupted';});
  process.once('SIGTERM',()=>{terminal='interrupted';});
  const heartbeat=setInterval(health,5000);
  try{
    health();console.log(root);
    while(!terminal&&Date.now()<end&&connection<16){
      await session();
      if(!terminal&&Date.now()<end)await sleep(Math.min(1000*Math.min(connection,10),end-Date.now()));
    }
    terminal??=Date.now()>=end?'duration':'attempt_limit';
  }finally{clearInterval(heartbeat);seal();health();console.log(JSON.stringify({terminal,counts}));}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  main(process.argv.slice(2)).catch(e=>{console.error(e.message);process.exitCode=1;});
}
