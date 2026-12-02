import assert from 'node:assert/strict';
import {acknowledges,decode} from './liquidation_tape.mjs';
const now=1700000000200;
const msg={topic:'allLiquidation.BTCUSDT',type:'snapshot',ts:now-50,data:[
  {T:now-100,s:'BTCUSDT',S:'Buy',v:'0.01',p:'60000.3'},
  {T:now-105,s:'BTCUSDT',S:'Sell',v:'0.023',p:'60031.7'}]};
const rows=decode(msg,now);
assert.deepEqual(rows.map(r=>r.liquidated_position),['long','short']);
assert.equal(rows[1].frame_item_index,1);
assert.equal(rows[0].exchange_us,(now-100)*1000);
assert.equal(rows[0].bankruptcy_price,'60000.3');
assert.equal(decode(msg,now+3500)[0].fresh,false);
assert.throws(()=>decode({...msg,topic:'allLiquidation.SOLUSDT'},now));
assert.throws(()=>decode({...msg,data:[{...msg.data[0],v:'-2'}]},now));
assert(acknowledges({op:'ping',req_id:'p',success:true,ret_msg:'pong',conn_id:'c'},'ping','p'));
assert(!acknowledges({op:'subscribe',req_id:'old',success:true,conn_id:'c'},'subscribe','new'));
console.log('Bybit batched events, timing, raw side, quantity, price and acknowledgments verified.');
