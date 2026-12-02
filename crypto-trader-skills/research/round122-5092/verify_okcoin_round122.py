"""Validate historical client size tests and the reused issuer depth example without network calls."""
from hashlib import sha1,sha256
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from bs4 import BeautifulSoup
import ast,json,re

ROOT=Path(__file__).resolve().parent
PRIOR=ROOT.parents[1]/'round112'/'okcoin5092'
PINS={
 'public-ccs-and-market-source-index.json':'92b626c6dd2b44afdac3886dd702e9721434c250820d0111a3a7a82a67e70ba4',
 'dated-ccs-and-issuer-archive-receipts.json':'e0292aeea8efd9e681743919735f0bd24d4809e94da292238723ef30837114cc',
 'peer-tests-and-original-issuer-doc-receipts.json':'86196f479077677e4e6707321d51bf8bf8addbf2e04995104ebe6c32148a39d9',
 'exact-archival-depth-counterpart-index.json':'9128fa24b863e594892cf07c8473c2c999f8b4529d4cf524a561efc5b42cb82f',
}

def checked(path,digest,length=None):
    raw=path.read_bytes(); assert sha256(raw).hexdigest()==digest and (length is None or len(raw)==length),path
    return raw

base,dated,tests,indexes=[json.loads(checked(ROOT/name,digest)) for name,digest in PINS.items()]
rows={row.get('label',row.get('name')):row for row in base+dated+tests+indexes}
raw={}
for name,row in rows.items():
    if 'file' in row:
        raw[name]=checked(ROOT/row['file'],row['sha256'],row['bytes'])
        if row.get('git_blob'):
            assert sha1(f'blob {len(raw[name])}\0'.encode()+raw[name]).hexdigest()==row['git_blob']

release=json.loads(raw['ccs-publisher-pypi'])['urls'][0]
assert release['digests']['sha256']==rows['ccs-0.1.10-source']['sha256']
assert release['upload_time_iso_8601'].startswith('2017-02-22')
with ZipFile(BytesIO(raw['ccs-0.1.10-source'])) as z:
    src=z.read('ccs-0.1.10/ccs/okcoin/public/__init__.py').decode().replace('\r','')
    cn=z.read('ccs-0.1.10/ccs/okcoincn/configuration.py')
    assert b'HOSTNAME = "www.okcoin.cn"' in cn
    assert b'depth.do?' in z.read('ccs-0.1.10/ccs/okcoin/configuration.py')
    assert b'exec(DEPTH_METHOD)' in z.read('ccs-0.1.10/ccs/okcoincn/public/__init__.py')
    depth=next(x for x in ast.parse(src).body if isinstance(x,ast.FunctionDef) and x.name=='depth')
    assert [ast.unparse(x) for x in depth.args.defaults]==['None','1']
    code=ast.unparse(depth)
    for target in ("params['size'] = size","params['merge'] = merge","urllib.parse.urlencode(params)","return core.get("):
        assert target in code

peer=[]
for venue,market in (('cn','btc_cny'),('com','btc_usd')):
    label=f'tests-testApi-testPublic-testOkcoin{venue}-testDepth.py'
    tree=ast.parse(raw[label].decode())
    functions={x.name:x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name in ('testSize','setUp')}
    test=ast.unparse(functions['testSize']); all_text=raw[label].decode()
    assert 's = 2' in test and '.public.depth(self.symbol, size=s)' in test and market in all_text
    assert "self.assertLessEqual(len(d['asks']), s)" in test and "self.assertLessEqual(len(d['bids']), s)" in test
    r=rows[label]; peer.append({'market':market,'source':r['request_url'],'sha256':r['sha256'],'git_blob_sha1':r['git_blob']})
ci=json.loads(raw['ccs-feb-dated-ci-status']); assert ci['statuses']==[] and ci['total_count']==0

def text(body):
    return BeautifulSoup(body,'html.parser').get_text(' ',strip=True)

def book(body):
    match=re.search(r'\{\s*"asks"\s*:\s*\[.*?\]\s*,\s*"bids"\s*:\s*\[.*?\]\s*\}',text(body),re.S)
    assert match
    return json.loads(match[0])

old_file=PRIOR/'2016-cn-old-rest-doc.body'
old_hash='60b130d8f77aafc07dedba607d2ab2a5a63736919dfa68cbcf7eb23e3d2d2779'
base_book=book(checked(old_file,old_hash))
assert len(base_book['asks'])==5 and len(base_book['bids'])==7
fixture=[]
for capture,pair in (('20140717034633','BTC/CNY'),('20150614051855','BTC/USD')):
    label='issuer-publicapi-'+capture; assert book(raw[label])==base_book and pair in text(raw[label])
    assert '各取当前的前200条' in text(raw[label]); fixture.append({'capture':capture,'displayed_market':pair,
      'source':rows[label]['request_url'],'sha256':rows[label]['sha256']})
assert all(x['capture_count']==0 for x in indexes if x['status']==200)
assert len([x for x in indexes if x['status']==200])==4
assert 'No Captures found' in json.loads(raw['commoncrawl-2017-04-usd-size2'])['message']
assert '2014-12-23 to 2015-11-07' in text(raw['data-provider-downloads']) and '2,124,649 rows' in text(raw['data-provider-downloads'])

report={'strategy_id':5092,
 'coverage':[[5092,'Pending — dated size-two client tests bound their own requests',
   'The February 2017 CCS tests explicitly cap BTC/CNY and BTC/USD responses at two rows per side when requesting size=2 with merge=1. A historical passing run and the original unmerged wire response remain unverified. Older 2014 CNY and 2015 USD issuer documents reuse the exact 12-row tutorial book that appears in the 2016 source evidence. No synchronized author-period order book, print clocks, financed account or matching fills were recovered.']],
 'results':[],'metrics':None,'closed_replays':0,
 'peer_client':{'version':'ccs 0.1.10','publisher_release_utc':release['upload_time_iso_8601'],'publisher_release_hash':release['digests']['sha256'],
    'github_commit':ci['sha'],'ci_status_count':ci['total_count'],'observed_assertion':'Each returned side must have no more than two rows.',
    'query':'The wrapper includes size=2 and its default merge=1. The original Groovy request omits merge.', 'test_sources':peer},
 'issuer_fixture_lineage':{'source_captures':fixture,'later_cny_capture_sha256':old_hash,'book_tuple_counts':{'asks':5,'bids':7},
    'interpretation':'The exact example is reused across years and trading currencies. It has no event timestamp or explicit size=2 request.'},
 'archive_checks':[{k:x[k] for k in ('label','status','url','sha256','capture_count') if k in x} for x in indexes],
 'alternate_market':{'public_best_quote_archive':'https://bitcoinpricedata.com/downloads/','cny_coverage':['2014-12-23','2015-11-07'],
    'resolution_limit':'Best bid/ask plus a depth imbalance statistic, no level-by-level third price.',
    'dated_research_capture_without_published_tape':'https://proceedings.mlr.press/v55/amjad16.html'},
 'required':'A matching 2016 BTC/CNY REST response for size=2 with merge omitted, causal multi-level depth and original print IDs, original financing, and attributable native order fills and close.',
 'reproduction':'Run python verify_okcoin_round122.py from retained round122/okcoin5092 scratch. Requires prior Round112 issuer body and BeautifulSoup. Checks source and receipt hashes offline, and never executes the live client tests.',
 'input_sha256':PINS}
encoded=(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode(); output=ROOT/'round122-5092-peer-size-tests-and-fixture-lineage.json'; output.write_bytes(encoded); print(output.name,sha256(encoded).hexdigest())