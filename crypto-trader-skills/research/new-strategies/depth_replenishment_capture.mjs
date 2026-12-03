// Finite, public-only tape with separate receipt and exchange clocks.
import { createWriteStream, writeFileSync } from 'node:fs';
import { once } from 'node:events';
import { join } from 'node:path';
import { createGzip } from 'node:zlib';
import { pipeline } from 'node:stream/promises';
import { PassThrough } from 'node:stream';

const folder = process.argv[2];
const symbols = ['BTCUSD', 'ETHUSD', 'SOLUSD', 'XRPUSD'];
const endpoint = 'wss://socket-ind-pub.testnet.deltaex.org';
const deadline = Date.parse('2026-12-03T03:55:04Z');
if (!folder || Date.now() >= deadline) throw Error('Missing folder or expired registration');

const output = createWriteStream(join(folder,'tape.jsonl.gz'), {flags:'wx'});
await once(output,'open');
const input = new PassThrough();
const finished = pipeline(input,createGzip(),output);
let sequence = 0;
function record(message) {
  const entry = { sequence:sequence++, wall_ms:Date.now(),
    mono_us:Number(process.hrtime.bigint()/1000n), message };
  input.write(JSON.stringify(entry)+'\n');
}
record({type:'capture_start',endpoint,symbols,deadline});
const socket = new WebSocket(endpoint);
let terminal = '';
function stop(reason) {
  if (terminal) return;
  terminal = reason;
  clearTimeout(timer);
  record({type:'capture_stop',reason});
  input.end();
  socket.close();
}
const timer = setTimeout(()=>stop('scheduled_deadline'),Math.max(0,deadline-Date.now()));
socket.onopen = () => {
  record({type:'connection_open'});
  socket.send(JSON.stringify({type:'subscribe',payload:{channels:[{name:'ob_l2',symbols}]}}));
};
socket.onmessage = event => {
  if (terminal) return;
  try {record(JSON.parse(event.data));} catch {stop('unparseable_message');}
};
socket.onerror = ()=>stop('socket_error');
socket.onclose = ()=>stop('closed');
await finished;
writeFileSync(join(folder,'terminal.json'),JSON.stringify({terminal,records:sequence,end_ms:Date.now()})+'\n',{flag:'wx'});
