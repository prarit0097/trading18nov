from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
from bs4 import BeautifulSoup
import difflib,json,re
parser=ArgumentParser()
parser.add_argument("--scratch", type=Path, required=True)
parser.add_argument("--archive-root", type=Path, required=True)
args=parser.parse_args()
p=args.scratch
base=args.archive_root
older=json.loads((p/'fmex-author-revision-receipts.json').read_bytes())
fence=re.compile(r'``` javascript[^\n]*\n(.*?)\n```',re.S)
def source(doc):
    text=doc.decode('utf-8').replace('\r\n','\n')
    return fence.search(text).group(1).strip().replace('\ufeff','')
def h(data):
    return sha256(data).hexdigest()
revision_info={}
prior_publisher=json.loads((p/'fmex-2020-publisher-receipts.json').read_bytes())
for id_, receipt in prior_publisher.items():
    raw=(p/f'publisher2020-{id_}.body').read_bytes()
    assert h(raw)==receipt['sha256']
    sphere=BeautifulSoup(raw,'html.parser')
    historical=sphere.select_one('pre').get_text().strip().replace('\r\n','\n')
    pinned_source=source((base/f'round96/fmex10-11/{id_}.md').read_bytes())
    assert 'lastPrice< minPrice || lastPrice > maxPrice' in historical
    assert 'Sleep(1000 * 60);' in historical
    assert re.search(r'if \(!checkRisk\(ticker\)\).*?\}\s+cleanPosition\(\);',historical,re.S)
    assert re.search(r'function onexit\(\).*?cancelAllOrder\(\)',historical,re.S)
    def extract_decision_logic(code):
        return code[code.index('function checkRisk(ticker)'):].strip()
    removed=added=0
    for line in difflib.ndiff(historical.splitlines(),pinned_source.splitlines()):
        removed+=int(line.startswith('- '))
        added+=int(line.startswith('+ '))
    revision_info[id_]={'historical_publisher':receipt,'historical_executable_sha256':h(historical.encode()),
        'historical_executable_matches_pinned':historical==pinned_source,
        'historical_risk_and_exit_block_matches_pinned':extract_decision_logic(historical)==extract_decision_logic(pinned_source),
        'historical_to_pinned_source_lines_removed':removed,'historical_to_pinned_source_lines_added':added,
        'historical_parameter_defaults_verified':False}
for id_, record in older.items():
    docs=[]
    for part in record['revisions']:
        data=(p/f'{id_}-{part["sha"]}.body').read_bytes()
        assert h(data)==part['source']['sha256']
        docs.append((data,part))
    original=(base/f'round96/fmex10-11/{id_}.md').read_bytes()
    expected={'10':'abac7a99790b413272b26cfbe0fb3dfcca1eff3aad1b2b906666b66cafd89794','11':'7d37eee202cf679f50fd7d01263b494808a01ef53ceeb7e13b23d24aa36ddfc6'}[id_]
    assert h(original)==expected
    for document in [original]+[x[0] for x in docs]:
        code=source(document)
        assert 'lastPrice< minPrice || lastPrice > maxPrice' in code
        assert 'Sleep(1000 * 60);' in code
        assert re.search(r'if \(!checkRisk\(ticker\)\).*?\}\s+cleanPosition\(\);',code,re.S)
        assert re.search(r'function onexit\(\).*?cancelAllOrder\(\)',code,re.S)
        assert re.search(rb'\|minPrice\|9000\|',document) and re.search(rb'\|maxPrice\|30000\|',document)
    revision_info[id_].update(mirror_revisions=[part for _,part in docs],
        oldest_mirror_executable_matches_pinned=source(docs[-1][0])==source(original),
        oldest_mirror_executable_sha256=h(source(docs[-1][0]).encode()),
        pinned_executable_sha256=h(source(original).encode()),
        oldest_mirror_document_sha256=h(docs[-1][0]), pinned_document_sha256=expected)
prior=base/'round108/fmex'
convert=(prior/'issuer-related-360046078873.body').read_bytes()
notice=(prior/'archived-issuer-notice.html').read_bytes()
money=BeautifulSoup(convert,'html.parser')
terms=BeautifulSoup(notice,'html.parser').get_text(' ',strip=True)
paragraph=' '.join(money.select_one('.article-body').get_text(' ',strip=True).split())
assert '按3月1日市场均价' in paragraph
assert '账户总权益(不含未实现盈亏)' in paragraph
assert '以3月1日（折算债务时间）币价作为依据' in terms
assert 'BTC' in terms and 'FUSD' in terms
print({k:{x:y for x,y in z.items() if x!='mirror_revisions'} for k,z in revision_info.items()})
report={
 'strategy_ids':[10,11], 'status':'pending', 'mirror_revision_lineage':revision_info,
 'price_guard':'Both September 2020 public publisher archives, earliest GitHub mirrors and pinned sources pause quoting for 60 seconds outside their configured price bands and then continue position-cap cleanup. On exit they cancel orders. The pinned defaults are 9,000–30,000. The 2020 HTML does not expose the defaults. There is no FUSD debt-balance or cumulative BTC credit stop.',
 'conversion':'Issuer March debt booking uses contract equity frozen at the shutdown, excluding unrealized P&L, and converts at the March 1 market average. June policy credits BTC next day and deducts FUSD using that same conversion basis.',
 'credit_measurement':'The eligible BTCUSD_P order amount is contract quantity in USD face. That face amount is not the FUSD amount removed. For a credited B BTC the matched debit would be B times the issuer conversion rate in FUSD per BTC, subject to actual eligibility and accounting. The exact numerical rate and any matched account postings remain unverified.',
 'issuer_conversion_capture_sha256':h(convert),'issuer_credit_notice_sha256':h(notice),
 'issuer_conversion_notice':json.loads((prior/'source-receipts.json').read_bytes())['issuer-related-360046078873']['final_url'],
 'reopened_credit_policy':json.loads((prior/'fmz-native-round108-10-11-fmex-credit-and-book-boundary.json').read_bytes())['issuer_credit_policy']['url'],
 'results':[],
}
out=p/'round112-fmex-conversion-boundary.json'
out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(h(out.read_bytes()))
