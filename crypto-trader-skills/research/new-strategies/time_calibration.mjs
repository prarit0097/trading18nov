// Bounded public measurement. This observer never adjusts clocks or submits orders.
import {writeFile} from 'node:fs/promises';
import {setTimeout as delay} from 'node:timers/promises';

const wsUrl = 'wss://socket-ind-pub.testnet.deltaex.org';
const bybitUrl = 'https://api.bybit.com/v5/market/time';
const deltaUrl = 'https://cdn-ind.testnet.deltaex.org/v2/history/candles';
const stamp = () => ({wall_ms: Date.now(), mono_us: Number(process.hrtime.bigint() / 1000n)});

async function socketSample() {
  const attempt = {opened: null, ping: null, subscription: null, pong: null,
    snapshot: null, books: [], terminal: null};
  await new Promise(resolve => {
    const socket = new WebSocket(wsUrl);
    let finished = false;
    const finish = reason => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      attempt.terminal = {reason, ...stamp()};
      try { socket.close(); } catch {}
      resolve();
    };
    const timer = setTimeout(() => finish('time_limit'), 6000);
    socket.onopen = () => {
      attempt.opened = stamp();
      attempt.ping = stamp();
      socket.send(JSON.stringify({type: 'ping'}));
      attempt.subscription = stamp();
      socket.send(JSON.stringify({type:'subscribe',payload:{channels:[
        {name:'system_status'}, {name:'ob_l1',symbols:['BTCUSD']}
      ]}}));
    };
    socket.onmessage = e => {
      const receipt = stamp();
      const msg = JSON.parse(e.data);
      if (msg.type === 'pong' && !attempt.pong) attempt.pong = {receipt, message:msg};
      if (msg.type === 'system_status' && msg.event === 'snapshot' && !attempt.snapshot) {
        attempt.snapshot = {receipt, message:msg};
      }
      if (msg.type === 'ob_l1' && msg.sy === 'BTCUSD' && attempt.books.length < 12) {
        attempt.books.push({receipt, message:msg});
      }
      if (attempt.books.length === 12 && attempt.pong && attempt.snapshot) finish('sample_size');
    };
    socket.onclose = () => finish('closed');
    socket.onerror = () => finish('socket_error');
  });
  return attempt;
}

async function httpSamples(bybit) {
  const result = [];
  for (let i = 0; i < 8; i++) {
    const start = stamp();
    // Distinct one-minute query bounds reduce HTTP response reuse.
    const end = Math.floor(start.wall_ms/1000) - i - 120;
    const url = bybit ? bybitUrl : deltaUrl + '?symbol=BTCUSD&resolution=1m&start=' + (end-120) + '&end=' + end;
    const row = {url, start};
    result.push(row);
    try {
      const response = await fetch(url, {headers:{'cache-control':'no-cache'},signal:AbortSignal.timeout(5000)});
      const raw = await response.text();
      row.end = stamp();
      row.status = response.status;
      row.date_header = response.headers.get('date');
      row.age = response.headers.get('age');
      row.cache = response.headers.get('x-cache');
      const data = JSON.parse(raw);
      if (bybit && response.ok && data.retCode === 0) row.server_ns = data.result.timeNano;
      if (!bybit) row.success = data.success === true;
    } catch (error) {
      row.end = stamp();
      row.error_type = error.name;
    }
    await delay(175);
  }
  return result;
}

const begin = stamp();
const [socket, bybit, delta] = await Promise.all([
  (async () => {
    const groups = [];
    for (let i=0; i<4; i++) {
      groups.push(await socketSample());
      if (i < 3) await delay(1000);
    }
    return groups;
  })(), httpSamples(true), httpSamples(false)
]);
const result = {begin, end:stamp(), socket_url:wsUrl, socket, bybit_http:bybit, delta_http:delta};
await writeFile(process.argv[2],JSON.stringify(result,null,2)+'\n',{flag:'wx'});
