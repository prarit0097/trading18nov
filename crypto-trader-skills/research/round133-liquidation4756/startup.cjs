const assert = require('node:assert/strict');
const fs = require('node:fs');
const crypto = require('node:crypto');
const vm = require('node:vm');
const doc = fs.readFileSync(process.argv[2]);
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
assert.equal(hash(doc), 'd6406ab6d455aaae0debd9aafe959b8d72e65a7367bd35fb49abd8b7fd4b49f8');
const mark = String.fromCharCode(96).repeat(3);
const source = doc.toString('utf8').split(mark + ' javascript')[1].split(mark)[0].trim();
assert.equal(hash(source), '2e1288878ceda613b9fedc505225188c2d67ef0583664b9f8cd7680fc5eba1e0');
const hostDefaults = {
  openDistance: 0, cancelOrderTime: 1, tickPeriod: 15, margin: 20,
  buyMinute: -1, sellMinute: -1, contractType: 'swap', orderType: 0,
  orderVolume: 3, qtyValueSequence: '0.4626,', xbtApi: false
};
const methods = ['GetPrecision', 'GetPricePrecision', 'GetAmountPrecision'];
const assertions = [];
for (const currency of ['BTC_USD','ETH_USD','BTC_USDT','ETH_USDT']) {
  for (const existing of [0,1,2]) {
    const calls = [];
    const attempt = name => (...values) => calls.push([name,...values]);
    const exchange = {
      SetContractType: attempt('SetContractType'), SetMarginLevel: attempt('SetMarginLevel'),
      GetCurrency: () => currency, SetMaxBarLen: attempt('SetMaxBarLen'),
      GetAccount: attempt('GetAccount'), GetOrders: attempt('GetOrders')
    };
    const $ = Object.fromEntries(methods.slice(0,existing).map(method => [method,() => calls.push([method])]));
    const context = {...hostDefaults, $, exchange, exchanges:[exchange], _G:() => null, LogProfit:attempt('LogProfit'),
      Dial:attempt('Dial'), Log:attempt('Log'), Sleep:attempt('Sleep')};
    let detail;
    try { new vm.Script(source+'\nmain();').runInNewContext(context,{timeout:1000,contextCodeGeneration:{strings:false,wasm:false}}); }
    catch (error) { detail = [error.name,error.message]; }
    assert.deepEqual(detail,['TypeError','$.'.concat(methods[existing],' is not a function')]);
    assert.ok(!calls.some(([name])=>['Dial','GetAccount','GetOrders','Sleep'].includes(name)));
    assertions.push({currency,prior_exports_fixture_count:existing,error:detail,calls});
  }
}
const noLibrary = assertions.filter(r => !r.prior_exports_fixture_count);
const createUrl = (kind,flag) => {
  const name = kind.replace('_','').toLowerCase();
  return 'wss://fstream.binance.com/ws/' + (flag?name:name+'t') + '@forceOrder';
};
const routes = noLibrary.map(({currency})=>({currency,balance_alias:currency.endsWith('_USD'),
  default_url:createUrl(currency,false),override_url:createUrl(currency,true)}));
for (const route of routes) assert.ok(!/_(perp|PERP)/.test(route.default_url+route.override_url));
const out = {source_document_sha256:hash(doc),source_javascript_sha256:hash(source),
  startup_checks:assertions,constructor_requires:methods,routes};
fs.writeFileSync(process.argv[3],JSON.stringify(out,null,2)+'\n','utf8');
console.log(hash(fs.readFileSync(process.argv[3])),assertions.length);
