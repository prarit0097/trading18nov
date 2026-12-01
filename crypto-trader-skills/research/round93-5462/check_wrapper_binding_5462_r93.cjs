const assert = require('node:assert/strict');
const { readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const { createHash } = require('node:crypto');
const vm = require('node:vm');

const content = readFileSync(join(__dirname, 'public/20220925110612.js'), 'utf8');
const hash = createHash('sha256').update(content).digest('hex');
assert.equal(hash,'763036d5e4dd0fdf02604c95a37c358b0f8c893b7aa3ae5312345576243d8e60');
assert.equal((content.match(/\buuid\(16\)/g) || []).length,4);
assert.equal(/\b(?:function|let|const|var)\s+uuid\b/.test(content),false);

const wrappers = ['Buy', 'BuyClose', 'Sell', 'SellClose'];
const selections = wrappers.map((name) => {
    const start = content.indexOf('function '+name+'(symbol, amount) {');
    assert.ok(start >= 0);
    const end = content.indexOf('\n}',start);
    assert.ok(end > start);
    return content.slice(start,end+2);
});
const brokerStatement = /^let brokerId = '[A-Za-z0-9]+';/m.exec(content);
assert.ok(brokerStatement);
const entryPoints = brokerStatement[0]+'\n'+selections.join('\n');

const outputs = [];
for (const uppercasePresent of [false, true]) {
    for (const symbol of ['BTCUSDT','ETHUSDT']) {
        for (const wrapper of wrappers) {
            let reportedIO = 0;
            let uppercaseInvocations = 0;
            const context = {
                exchange: Object.freeze({
                    IO() {
                        reportedIO += 1;
                        throw new Error('The offline test transport cannot execute calls.');
                    },
                }),
                Log() {},
            };
            if (uppercasePresent) {
                context.UUID = () => {
                    uppercaseInvocations += 1;
                    return 'diagnostic uppercase placeholder only';
                };
            }
            const script = new vm.Script(entryPoints+'\n'+wrapper+'('+JSON.stringify(symbol)+', 0.01)');
            let failure;
            try {
                script.runInNewContext(context, {
                    timeout: 1000,
                    contextCodeGeneration: {strings:false,wasm:false},
                });
            } catch (e) {
                failure = {name: e.name, message:e.message};
            }
            assert.deepEqual(failure,{name:'ReferenceError',message:'uuid is not defined'});
            assert.equal(reportedIO,0);
            assert.equal(uppercaseInvocations,0);
            outputs.push({wrapper,symbol,uppercase_binding_present:uppercasePresent,
                          error:failure,transport_calls:reportedIO,uppercase_calls:uppercaseInvocations});
        }
    }
}

writeFileSync(join(__dirname,'r93-wrapper-binding.json'),
    JSON.stringify({source_sha256:hash,case_count:outputs.length,cases:outputs},null,2)+'\n');
console.log('Verified',outputs.length,'offline wrapper cases with zero transport calls.');
