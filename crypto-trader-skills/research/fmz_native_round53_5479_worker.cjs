'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');
const assert = require('node:assert/strict');
const nativeProcess = require('node:process');
const fmz = require('./fmz-wasm-engine.cjs');
const read = name => fs.readFileSync(path.join(__dirname, name));
const sha = data => createHash('sha256').update(data).digest('hex');

class Completed extends Error {}

function execute(input) {
    const delay = 200000;
    const logs = createHash('sha256');
    const r = {depth: [0, 0], accounts: [0, 0], completed: [0, 0],
               maxRate: [0, 0], maxBookAge: [0, 0], submissions: [], terminal: [null, null]};
    let clock = input.start;
    const cursor = [0, 0];
    const feed = input.markets.map(market => market.book);
    const names = input.saved_settings.map(m => m.eid);
    function advance() {
        clock += delay;
        if (clock >= input.end) throw new Completed();
    }
    const exchanges = names.map((name, market) => ({
        GetDepth() {
            advance();
            const rows = feed[market];
            while (cursor[market] + 1 < rows.length && rows[cursor[market] + 1][0] <= clock) {
                cursor[market] += 1;
            }
            const [received, venue, local, values] = rows[cursor[market]];
            assert.ok(received === Math.max(venue, local) && received <= clock);
            logs.update(`${market},${clock},${received}\n`);
            r.depth[market] += 1;
            r.maxBookAge[market] = Math.max(r.maxBookAge[market], clock - received);
            r.terminal[market] = [clock, received];
            const Asks = [], Bids = [];
            for (let i = 0; i < values.length; i += 4) {
                if (values[i] && values[i+1]) Asks.push({Price: values[i], Amount: values[i+1]});
                if (values[i+2] && values[i+3]) Bids.push({Price: values[i+2], Amount: values[i+3]});
            }
            return {Asks, Bids};
        },
        GetAccount() {
            advance();
            r.accounts[market] += 1;
            const {balance, stocks} = input.saved_settings[market];
            return {Balance: balance, Stocks: stocks, FrozenBalance: 0, FrozenStocks: 0};
        },
        GetName() { return name; },
        Buy(price, amount) {
            r.submissions.push(['Buy', clock, name, price, amount]);
            throw new Error('Order path reached. This no-order replay requires fill validation.');
        },
        Sell(price, amount) {
            r.submissions.push(['Sell', clock, name, price, amount]);
            throw new Error('Order path reached. This no-order replay requires fill validation.');
        },
    }));
    const native = fmz.VCtx({start:'2019-12-01 00:00:00 +0000',end:'2019-12-01 01:00:00 +0000',
        period:'1h',basePeriod:'1m',exchanges:[{eid:'Bitfinex',currency:'ETH_USD',fee:[0,0]}]}).scope;
    assert.equal(typeof native._D, 'function');
    const context = vm.createContext({exchanges, minRate: input.params.minRate,
        _D() { return new Date(clock/1000).toISOString(); },
        Log() {},
    });
    const flags = {timeout: 90000, contextCodeGeneration:{strings:false,wasm:false}};
    vm.runInContext(input.source,context,flags);
    const runCalc = context.calc;
    context.calc = (sell, buy) => {
        runCalc(sell, buy);
        const market = exchanges.indexOf(sell);
        assert.ok(market >= 0 && context.amount >= 0 && context.priceRate > 0);
        r.completed[market] += 1;
        r.maxRate[market] = Math.max(r.maxRate[market], context.priceRate);
    };
    try {
        vm.runInContext('main();',context,flags);
        throw new Error('Original main returned before the requested cutoff.');
    } catch (error) {
        if (!(error instanceof Completed)) throw error;
    }
    r.cutoff = clock;
    r.depth_witness_sha256 = logs.digest('hex');
    return r;
}

async function main() {
    await new Promise(resolve => setTimeout(resolve,400));
    let unauthorized = 0;
    global.__offlineProbe = () => { unauthorized += 1; throw new Error('Offline data only'); };
    const raw = read('r53-5479-eth-depth-input.json.gz');
    const input = JSON.parse(gunzipSync(raw));
    assert.equal(sha(input.source), input.source_sha256);
    const replay = execute(input);
    assert.equal(unauthorized, 0);
    const report = {input_sha256:sha(raw), source_sha256:input.source_sha256,
        engine_sha256:sha(read('fmz-wasm-engine.cjs')), worker_sha256:sha(read('replay_5479_eth_depth.cjs')), replay};
    const target = nativeProcess.argv[2] || 'r53-5479-summary.json';
    fs.writeFileSync(path.join(__dirname,target), JSON.stringify(report)+'\n');
}
main().catch(error => {
    fs.writeFileSync(path.join(__dirname,'r53-5479-runtime.txt'), String(error.stack || error));
    nativeProcess.exitCode=1;
});
