import json,re,sys
from hashlib import sha256
from pathlib import Path
p=Path(sys.argv[1]); npm=json.loads((p/'registry.json').read_bytes()); releases=json.loads((p/'releases.json').read_bytes()); main=json.loads((p/'main-commit.json').read_bytes()); tag=json.loads((p/'tag-ref.json').read_bytes()); prior=Path(sys.argv[2]);
assert npm['dist-tags']['latest']=='0.13.0'
assert max(tuple(map(int,v.split('.'))) for v in npm['versions'])==(0,13,0)
assert releases[0]['tag_name']=='v0.13.0' and not releases[0]['draft'] and not releases[0]['prerelease']
commit='60c22b87c9f9656f856a69e00a06c3502be327ab'; assert main['sha']==tag['object']['sha']==commit
broker=(p/'tag-broker.ts').read_bytes(); assert broker==(p/'main-broker.ts').read_bytes()
source=broker.decode(); driver=(p/'tag-driver.ts').read_text(encoding='utf8'); docs=(p/'tag-semantics.md').read_text(encoding='utf8');
assert "this.pending.filter((o) => o.id !== id || o.otype === 'market')" in source
assert 'return b.size === 0 ? NaN : b.avgPrice' in source
assert 'this.processTick(open, high, low, open)' in source
assert re.search(r"for \(const intrabar of bucket\.bars\) \{\s+this\.setBuiltins\(intrabar\);\s+processMagnifierIntrabar\(broker\);",driver)
assert '200,000-target-bar limit' in docs and 'calc_on_order_fills' in docs
assert 'use_bar_magnifier' not in prior.read_text(encoding='utf8')
inputs=[row for row in json.loads((p/'upstream-inputs.json').read_bytes())+json.loads((p/'broker-inputs.json').read_bytes()) if row['http']==200]
assert all(sha256((p/r['filename']).read_bytes()).hexdigest()==r['sha256'] for r in inputs)
report={
'coverage':[[4650,'Pending · upstream Piner release and main retain uncancelled zero-market orders','The official npm and GitHub latest release is 0.13.0. Tagged and main broker source match. It retains market orders after cancellation, and the documented lower-timeframe magnifier invokes the same queue matcher independently per row. No released correction or independently validated causal envelope resolves the known same-row ordering gap. No replay or score was promoted.']],
'results':[], 'public_source_witnesses':inputs,
'release_identity':{'npm_latest':npm['dist-tags']['latest'],'npm_published_at_utc':npm['time']['0.13.0'],'github_release':releases[0]['tag_name'],'github_published_at_utc':releases[0]['published_at'],'main_and_tag_commit':commit,'tag_and_main_broker_sha256':sha256(broker).hexdigest()},
'confirmed_semantics':{'source_declares_bar_magnifier':False,'tagged_cancel_keeps_market_orders':True,'tagged_flat_average_is_undefined':True,'magnifier_calls_same_order_matcher_per_intrabar':True,'magnifier_reexecutes_strategy_on_each_hour':False},
'references':{'actual_tagged_cancel':'https://github.com/heyphat/piner/blob/v0.13.0/src/runtime/builtins/strategy.ts#L1043-L1067','actual_magnifier_driver':'https://github.com/heyphat/piner/blob/v0.13.0/src/engine/driver.ts#L190-L209','magnifier_contract':'https://github.com/heyphat/piner/blob/v0.13.0/docs/pine-semantics.md#9-bar-magnifier-use_bar_magnifier','tradingview_same_execution_market_cancel':'https://www.tradingview.com/pine-script-docs/concepts/strategies/#order-placement-and-cancellation'},
'limitations':['Bar Magnifier can constrain the coarse daily path with ordered intrabars, but its matcher still fills against each intrabar range and opening price without repairing the unresolved queue or within-row ordering. Enabling it is a separate replay setting that the original script did not declare.','TradingView documents same-execution cancellation. A later market cancellation may be too late. The authored source requests and cancels while flat in one execution, the specific case the tagged broker excludes. This reference does not settle the historic FMZ engine.','No engine replay was started because registry and source checks did not identify a newer supported correction. The authored date-level close witness still requires actual FMZ quantity and cash settlement.']}
o=p/'fmz-native-round106-4650-piner-upstream-release-boundary.json'; o.write_text(json.dumps(report,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf8',newline='\n'); print(sha256(o.read_bytes()).hexdigest(),o.name)
