from hashlib import sha256
from pathlib import Path
from bs4 import BeautifulSoup
import json,re,sys
p=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent
manifests=('bch-oct1-capture-manifest.json','round119-642-bch-oct1-native-screen.json','author-guide-probe-manifest.json',
           'dated-guide-replay-manifest.json','author-fx-and-source-download-manifest.json','dated-fx-replay-manifest.json')
hashes={name:sha256((p/name).read_bytes()).hexdigest() for name in manifests}
market=json.loads((p/manifests[1]).read_bytes())
fx=json.loads((p/manifests[-1]).read_bytes()); code=[]
for row in fx:
 f=p/f'alinwo-fx-{row["archive_timestamp"]}.html'; payload=f.read_bytes(); assert sha256(payload).hexdigest()==row['body_sha256'] and row['status']==200
 soup=BeautifulSoup(payload,'html.parser'); txt=soup.get_text(' ',strip=True).replace('“','"').replace('”','"');
 assert 'November 12, 2018' in txt
 helper=re.search(r'function getUSDTratio\(\)\s*\{\s*var r = _C\(HttpQuery,"https://api\.coinmarketcap\.com/v2/ticker/825/"\);\s*var o = JSON\.parse\(r\);\s*return o\.data\.quotes\.USD\.price;\s*\}',txt)
 assert helper and 'last_updated' not in txt
 code.append(re.sub(r'\s+',' ',helper[0]))
assert len(set(code))==1 and len(code)==3
strategy=json.loads((p/'dated-guide-replay-manifest.json').read_bytes());
for row in strategy:
 f=p/f'alinwo-guide-{row["archive_timestamp"]}.html'; raw=f.read_bytes(); assert sha256(raw).hexdigest()==row['body_sha256'] and row['status']==200
 soup=BeautifulSoup(raw,'html.parser'); assert 'wpdmdl=4098' in soup.select_one('a.wpdm-download-link')['onclick']
original=p/'alinwo-2018-original-post.html'; original_html=original.read_bytes(); assert b'2018-11-29' in original_html
native={k:market['native_alternate_route'][k] for k in ('spot','futures','weekly_delivery_date','capture_manifest_sha256','raw_packet_counts','pair_count','first_pair','max_abs_basis','last_pair')}
report={'id':642,'classification':'Pending','metrics':None,'closed_replays':0,'results':[],
        'coverage': [642, 'Pending · archived USD helper and BCH venue screen verified',
            'Three dated author guides confirm the original CoinMarketCap single-token parser. Forty-two joined native BCH market states stayed below the 1.5% gate with the archived full-ticker quote. Exact helper responses and the original ordered execution and unwind remain missing.'],
        'author_2018_post':{'source_url':'https://www.cnblogs.com/alinwo/p/10037351.html','published':'2018-11-29','file':original.name,'sha256':sha256(original_html).hexdigest()},
        'author_recovered_strategy_guide_captures':[{k:r[k] for k in ('archive_timestamp','url','body_sha256','body_bytes')} for r in strategy],
        'author_recovered_fx_help':{'published_date':'2018-11-12','canonical_helper':code[0],
            'captures':[{k:r[k] for k in ('archive_timestamp','url','body_sha256','body_bytes')} for r in fx]},
        'publisher_source_package':{'author_visible_size':'5.17 KB','archived_html_download_id':4098,
            'archive_april_replay_status':404,'current_exact_status':404,'archive_index_prefix_attempt':'read timeout',
            'artifact_recovered':False},
        'new_bch_native_screen':native,'full_ticker_price_context':market['external_quote'],
        'bch_usdc_launch_chronology':{**market['published_bch_usdc_timing'],'issuer_retirement_source_availability':'Issuer FAQ was indexed with the date. The currently opened page and August 2020 Wayback replay serve a generic landing page. No retained issuer retirement-body receipt from these requests.'},
        'files_sha256':hashes,'required':market['remaining'],
        'finding':'The dated author helper confirms the exact single-token endpoint and JSON path. No example response or historical author runtime receipts were present. The newly captured BCH-USDT weekly window stayed below the original 1.5 percent gate across all 42 joined native ticker states when using the observed full-list CoinMarketCap Tether price. The published BCH-USDC example appears in independent launch evidence only after legacy shutdown.'}
body=(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode(); out=p/'round119-642-author-helper-and-bch-native-boundary.json'; out.write_bytes(body)
print(out.name,sha256(body).hexdigest()); print(hashes)
