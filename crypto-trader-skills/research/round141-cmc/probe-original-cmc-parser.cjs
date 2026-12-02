const { readFileSync, writeFileSync } = require('node:fs');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { runInNewContext } = require('node:vm');
const [sourcePath, fixturePath, reportPath] = process.argv.slice(2);
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const source = readFileSync(sourcePath);
assert.equal(sha(source), '15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f');
const code = source.toString('utf8').match(/processor\.getUSDTratio=function\(\)\{[\s\S]*?\n\s*\}/)[0];
const btc = JSON.parse(readFileSync(fixturePath,'utf8'));
assert.equal(btc.data.id,1);
const controls = {
    archived_single_token_BTC: btc,
    legacy_indexed_list_shape: {data:{'1':btc.data}},
    modern_array_shape: {data:[{id:825,quote:[{symbol:'USD',price:1}]}]},
};
const probes = [];
for (const [name, body] of Object.entries(controls)) {
    const queries = [];
    const result = runInNewContext(code + '\ntry { ({value:processor.getUSDTratio()}); } catch(error){ ({error:error.name}); }',{
        processor:{},_C:(fn,...args)=>fn(...args),HttpQuery:url=>{
            queries.push(url);
            return JSON.stringify(body);
        },
    },{timeout:1000,contextCodeGeneration:{strings:false,wasm:false}});
    assert.deepEqual(queries,['https://api.coinmarketcap.com/v2/ticker/825/']);
    probes.push({name,...result,queries});
}
assert.equal(probes[0].value,9265.84);
assert.equal(probes[1].error,'TypeError');
assert.equal(probes[2].error,'TypeError');
const result = {
    source_sha256:sha(source),
    helper_sha256:sha(code),
    control_sha256:sha(readFileSync(fixturePath)),
    scope:'Parser-only controls. Each HttpQuery response was supplied locally. The single-token example belongs to BTC and supplies no Tether quote or market outcome.',
    btc_asset_id:btc.data.id,
    sample_field_difference_seconds:btc.data.last_updated-btc.metadata.timestamp,
    original_helper_checks_returned_asset_identity:false,
    controls:probes,
};
writeFileSync(reportPath,JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result));
