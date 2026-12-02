"""Verify the dated KuMEX wrappers, archive route and inverse bar receipts offline."""
from hashlib import sha1, sha256
from pathlib import Path
import ast,json,re

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parents[1]
PINS={
 'dated-public-source-index.json':'471e99ed64976ddbe1e7ef271bfaa4058352e96c9ef080efa96690b5494173f3',
 'official-source-and-ui-receipts.json':'d01507104a5e4d6b9b9597b6e719044bef291824924e3a40543cffc2d3d2e501',
 'issuer-2020-query-receipts.json':'d12cec825a28df82a71a10ef88b8033c769ab90ff1f2939433d6f5e648f5c03d',
 'legacy-ui-script-receipts.json':'8b3550df972d9304e1cba5614090f373a1d2634cd7b146ecbd3d99c22a22a444',
 'legacy-kline-chunks-receipts.json':'6530774ce991e99df3f09b56547abcac4a36a331e2b3d2f390374e513382fce2',
}

def read(path,digest,length=None):
    raw=path.read_bytes(); assert sha256(raw).hexdigest()==digest and (length is None or len(raw)==length),path
    return raw

index,sources,market,ui,lazy=(json.loads(read(ROOT/name,digest)) for name,digest in PINS.items())
raw={}
for receipt in index+sources+market+ui+lazy:
    if 'file' not in receipt: continue
    path=ROOT/receipt['file']; body=read(path,receipt['sha256'],receipt['bytes']); raw[path.name]=body
    if receipt.get('git_blob_sha1'):
        assert sha1(f'blob {len(body)}\0'.encode()+body).hexdigest()==receipt['git_blob_sha1']

module=json.loads(raw['official-go-module-v103.body']); commit=json.loads(raw['official-april-demo-commit.body'])
tag=json.loads(raw['official-go-tag-v103.body'])
assert module['Time']=='2020-04-01T08:29:02Z' and module['Version']=='v1.0.3'
assert tag['object']['sha']=='a9a0c36a984d8828591d19561a2ca10148f4ad8a'
assert commit['sha']=='6bc17988a6d1fbbfa13fda357f54cbd90d209935'
assert commit['commit']['committer']['date']=='2020-04-29T09:56:27Z' and commit['commit']['verification']['verified']
for prefix in ('go103-','apr29demo-sdk-'):
    order=raw[prefix+'order.go.body']; http=raw[prefix+'http.go.body']; pos=raw[prefix+'position.go.body']
    order_fn=order[order.index(b'func (as *ApiService) CreateOrder'):].split(b'\n}',1)[0]
    assert b'NewRequest(http.MethodPost, "/api/v1/orders", params)' in order_fn
    assert b'jsoniter.Marshal(params)' in http and b'r.Body = b' in http
    assert re.search(rb'CurrentQty\s+string\s+`json:"currentQty"`',pos)
    if prefix.startswith('apr29'):
        assert re.search(rb'"size":\s*size,',order_fn)
    else:
        assert b'CreateOrder(params map[string]string)' in order_fn
fill=raw['go103-fill.go.body']
for field in (b'orderId',b'tradeId',b'fee',b'feeCurrency',b'settleCurrency',b'tradeTime'):
    assert b'json:"'+field+b'"' in fill

prior=BASE/'round94'/'kumex5661'/'5661.md'; src_hash='e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559'
md=read(prior,src_hash).decode('utf-8')
code=re.search(r'``` python\s+(.*?)```',md,re.S)[1]; parsed=ast.parse(code)
assert any(x.module=='kumex.client' and x.names[0].name=='Trade' for x in ast.walk(parsed) if isinstance(x,ast.ImportFrom))
loop,=[x for x in ast.walk(parsed) if isinstance(x,ast.While)]
assert not any(isinstance(x,ast.Try) for x in ast.walk(loop))
short,=[x for x in ast.walk(loop) if isinstance(x,ast.If) and ast.unparse(x.test)=='order_flag == -1 and now_price > high_track']
order=short.body[0].value; assert order.func.attr=='create_limit_order' and order.args[1].value=='buy'
assert ast.unparse(order.args[3])=='position_qty' and not order.keywords

for row in market:
    bars=json.loads(raw[row['file']]); assert row['status']==200 and bars['code']=='200000'
    assert len(bars['data'])==row['rows']==(3 if row['granularity_minutes']==480 else 0)
for row in ui:
    if row['name'].endswith('.js'):
        assert row['status']==200 and b'https://kitchen.kumex.com' in raw[row['file']]
assert len([q for q in ui if q['name'].endswith('.js')])==3
for row in lazy:
    if row['requested'].endswith('-cdx'): assert row['status']==200 and row['json_index']==[]
    else: assert row['status']==404

report={'strategy_id':5661,
 'coverage':[[5661,'Pending — dated KuMEX wrappers preserve the signed size and legacy chart payload remains missing',
             'Two April 2020 issuer Go code paths forward size without sign normalization. The original direct Python import still has no dated installation receipt. Archived issuer UI mains identify the legacy Kitchen host and three exact chart bundles, whose captures are unavailable. June 27 and September 23 inverse BTC issuer queries returned only 8-hour candles. Strategy configuration, causal 5-minute inputs and attributable fills remain unverified.']],
 'results':[],'metrics':None,'closed_replays':0,
 'pinned_author_source_sha256':src_hash,
 'dated_wrapper_witnesses':[
  {'publication':'KuMEX Go SDK 1.0.3','date_utc':module['Time'],'ref':tag['object']['sha'],'request_size':'Unchanged string map value serialized to JSON.'},
  {'publication':'KuMEX issuer API demo','date_utc':commit['commit']['committer']['date'],'ref':commit['sha'],'request_size':'Copies the size string into the JSON map unchanged.'}],
 'interpretation':'These Go variants corroborate the public Python SDK observations and are not dependencies of the author script. The strategy directly calls its installed Python Trade module with signed currentQty and has no exception handler in the main loop. A raised venue error would interrupt that loop before a subsequent order. No actual negative-size response was observed.',
 'settlement_boundary':'The dated Go fill model distinguishes server order and trade IDs, fees, fee currency, settle currency and trade time. Prior dated issuer protocol identifies XBTUSDM settlement in XBT. There is no matched author fill or settlement receipt here.',
 'issuer_bars':market,
 'legacy_frontend_main_receipts':[{k:z[k] for k in ('request_url','issuer_script_reference','sha256','status')} for z in ui if z['name'].endswith('.js')],
 'declared_chart_bundle_receipts':[{k:z[k] for k in ('declared_reference','final_url','status','sha256','json_index')} for z in lazy],
 'required':'Exact author configuration and Python installation, causal legacy Kitchen response and 5-minute native quote/print state, and identifiable order acceptance, fills, fees and funding through a close.',
 'reproduction':'Run python verify_kumex_round121.py from retained Round121 scratch. The verifier validates archived source, Git blob hashes and issuer candle receipts with no network or trading calls.',
 'input_sha256':PINS}
payload=(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode(); output=ROOT/'round121-5661-dated-wrapper-and-kitchen-ui-boundary.json'
output.write_bytes(payload); print(output.name,sha256(payload).hexdigest())