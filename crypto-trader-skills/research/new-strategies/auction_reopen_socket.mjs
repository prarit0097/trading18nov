// Public-only, single-opportunity recorder. Python supplies the verified monotonic deadline.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {decode} from './passive_microtape.mjs';

const markets=['BTCUSD','ETHUSD','SOLUSD','XRPUSD'];
const endpoints={coinbase:'wss://ws-feed.exchange.coinbase.com',kraken:'wss://ws.kraken.com/v2',delta:'wss://socket-ind-pub.testnet.deltaex.org'};
const requests={
  coinbase:{type:'subscribe',product_ids:['BTC-USD','ETH-USD'],channels:['auctionfeed']},
  kraken:{method:'subscribe',params:{channel:'ticker',symbol:['BTC/USD','ETH/USD'],event_trigger:'bbo',snapshot:true},req_id:1205},
  delta:{type:'subscribe',payload:{channels:[{name:'ob_l1',symbols:markets},{name:'mark_price',symbols:markets.map(s=>'MARK:'+s)}]}}
};
function packet(data) {
  if(typeof data!=='string') throw Error('Non-text frame');
  return {msg:JSON.parse(data),raw:data};
}
function selfTest() {
  assert.deepEqual(requests.coinbase.channels,['auctionfeed']);
  assert.equal(requests.kraken.params.event_trigger,'bbo');
  const original='{"type":"ob_l1","sy":"BTCUSD","ts":123,"lts":122,"bp":"10.20","ap":"10.21","bs":"3","as":"4"}';
  const p=packet(original);
  assert.equal(p.raw,original);
  assert.deepEqual(decode(p.msg,10),{symbol:'BTCUSD',received_ms:10,publish_us:123,kind:'book',exchange_us:122,bid:'10.20',bid_contracts:'3',ask:'10.21',ask_contracts:'4'});
  assert.equal(decode(packet('{"type":"mark_price","sy":"MARK:ETHUSD","ts":123,"p":"10.2"}').msg,10).kind,'mark');
  assert.throws(()=>packet('bad JSON'));assert.throws(()=>packet(new Uint8Array()));
}
function run(folder, connect=url=>new WebSocket(url)) {
  const paths=n=>path.join(folder,n), reg=JSON.parse(fs.readFileSync(paths('registration.json'),'utf8'));
  const clock=()=>process.hrtime.bigint(), end=BigInt(reg.stop_monotonic_ns),startBy=BigInt(reg.start_by_monotonic_ns);
  if(clock()>=startBy || clock()>=end || end-clock()>730000000000n)throw Error('Outside original event enrollment');
  const fd=fs.openSync(paths('wire.jsonl'),'wx'), hash=createHash('sha256'), max=96*1024**2;
  const sockets=[];let bytes=0,seq=0,done=false,timer;
  function emit(e,kind,msg={},raw) {
    if(done)return;
    const row={seq,ms:Date.now(),mono_us:Number(clock()/1000n),e,kind,msg,...(raw===undefined?{}:{raw})};
    const b=Buffer.from(JSON.stringify(row)+'\n');
    if(bytes+b.length>max-2048 && kind!=='terminal'){finish('size_bound');return;}
    fs.writeFileSync(fd,b);hash.update(b);bytes+=b.length;seq++;
  }
  function finish(reason) {
    if(done)return;emit('all','terminal',{reason});done=true;clearInterval(timer);
    fs.fsyncSync(fd);fs.closeSync(fd);
    fs.writeFileSync(paths('socket-end.json'),JSON.stringify({reason,bytes,records:seq,sha256:hash.digest('hex')}),{flag:'wx'});
    for(const socket of sockets){try{socket.close();}catch{}}
    setTimeout(()=>process.exit(reason==='deadline'?0:2),300);
  }
  function stopped(){return [paths('STOP'),path.join(folder,'..','STOP'),path.join(folder,'..','detector','STOP')].some(f=>fs.existsSync(f));}
  if(stopped()){finish('owner_or_quota');return;}
  emit('all','start',{endpoints,requests,reference:reg.reference,event_id:reg.event_id});
  timer=setInterval(()=>{
    if(stopped())finish('owner_or_quota');
    else if(clock()>=end)finish('deadline');
    else emit('all','watermark');
  },100);
  for(const [e,url] of Object.entries(endpoints)){
    const socket=connect(url);sockets.push(socket);
    socket.onopen=()=>{if(done)return;emit(e,'open');socket.send(JSON.stringify(requests[e]));emit(e,'sent',requests[e]);};
    socket.onmessage=({data})=>{
      if(done)return;
      if(clock()>=end){finish('deadline');return;}
      try {const {msg,raw}=packet(data);emit(e,'message',msg,raw);}
      catch{emit(e,'parse_error');finish('parse_error');}
    };
    socket.onerror=()=>{if(done)return;emit(e,'error');};
    socket.onclose=event=>{if(done)return;emit(e,'close',{code:event.code});};
  }
}
function fixtureSocket(url) {
  const venue=Object.keys(endpoints).find(e=>endpoints[e]===url);
  const fake={close(){},send(bytes){
    assert.deepEqual(JSON.parse(bytes), requests[venue]);
    const msg=venue==='delta'?{type:'subscriptions',channels:requests.delta.payload.channels}:
      venue==='coinbase'?{type:'subscriptions',channels:[{name:'auctionfeed',product_ids:['BTC-USD','ETH-USD']}]}:
      {method:'subscribe',success:true,result:{channel:'ticker',event_trigger:'bbo',symbol:'BTC/USD'}};
    queueMicrotask(()=>fake.onmessage({data:JSON.stringify(msg)}));
  }};
  queueMicrotask(()=>fake.onopen());
  return fake;
}
if(process.argv[2]==='--self-test')selfTest();
else if(process.argv[2]==='--fixture' && process.argv.length===4)run(process.argv[3],fixtureSocket);
else if(process.argv.length===3)run(process.argv[2]);
else throw Error('Requires capture directory from the verified local supervisor');

